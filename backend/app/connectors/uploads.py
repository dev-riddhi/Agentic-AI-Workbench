"""Read-only literal search over explicitly selected, revision-pinned uploads."""
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import monotonic
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import local_notes as notes, pdf_text, pdf_worker
from app.tools.file.file_security import get_upload_dir
from database.models import Document

PROVIDER = "uploads"
MAX_FILES = 8
PDF_FORMAT = f"pdf-v1:{version('pypdf')}\0".encode()
MAX_HITS = 8
EXCERPT = 400
REF = r"^[0-9a-f-]{36}/[0-9a-f]{64}$"
INSUFFICIENT = "Insufficient evidence in the selected documents."


class Search(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=120, description="Literal text to find within a line.")
    offset: int = Field(default=0, ge=0, le=MAX_FILES * notes.MAX_BYTES)


class Source(BaseModel):
    document_id: UUID
    title: str = Field(max_length=255)
    revision: str = Field(pattern=notes.DIGEST)
    slot: int = Field(ge=1, le=MAX_FILES)
    page: int | None = Field(default=None, ge=1, le=pdf_worker.MAX_PAGES)
    line: int = Field(ge=1, le=notes.MAX_BYTES)
    start: int = Field(ge=0, le=notes.MAX_BYTES)

    @property
    def citation(self):
        page = f":P{self.page}" if self.page else ""
        return f"[D{self.slot}{page}:L{self.line}]"


@dataclass(frozen=True)
class Text:
    id: UUID
    title: str
    revision: str
    pages: list[list[str]]

    @property
    def pdf(self):
        return self.title.lower().endswith(".pdf")

    @property
    def ref(self):
        return f"{self.id}/{self.revision}"


def _files(db: Session, owner: UUID, ids: list[UUID]):
    if not 1 <= len(ids) <= MAX_FILES or len(set(ids)) != len(ids):
        raise notes.Unavailable
    rows = db.execute(select(Document.id, Document.name, Document.file_path).where(
        Document.owner_id == owner, Document.id.in_(ids)
    ))
    documents = {row.id: row for row in rows}
    if len(documents) != len(ids):
        raise notes.Unavailable
    try:
        root = get_upload_dir(owner)
    except (OSError, RuntimeError, ValueError):
        raise notes.Unavailable from None
    for key in ids:
        doc = documents[key]
        path = Path(doc.file_path)
        prefix, _, name = path.name.partition("_")
        if (path.parent != root or path.suffix.lower() not in {".md", ".txt", ".pdf"}
                or not re.fullmatch(r"[0-9a-f]{32}", prefix) or name != doc.name
                or not name.isprintable() or len(name) > 255 or ":" in name):
            raise notes.Unavailable
        pdf = path.suffix.lower() == ".pdf"
        raw = notes.read_bytes(path, pdf_worker.MAX_BYTES if pdf else notes.MAX_BYTES)
        # Invalidate PDF line coordinates if the extraction format or parser changes.
        digest = sha256(PDF_FORMAT if pdf else b"")
        digest.update(raw)
        yield key, name, raw, digest.hexdigest(), pdf


def load(db: Session, owner: UUID, ids: list[UUID], refs: list[str] | None = None) -> list[Text]:
    if refs is not None and len(refs) != len(ids):
        raise notes.Unavailable
    deadline = monotonic() + pdf_text.BATCH_SECONDS
    texts = []
    for key, name, raw, revision, pdf in _files(db, owner, ids):
        if refs is not None and refs[len(texts)] != f"{key}/{revision}":
            raise notes.Unavailable
        try:
            pages = pdf_text.extract(raw, deadline) if pdf else [notes.decode(raw)]
        except pdf_text.Unavailable as exc:
            raise pdf_text.Unavailable(f"D{len(texts) + 1} · {exc}") from None
        texts.append(Text(key, name, revision, pages))
    return texts


def _ids(refs: list[str]) -> list[UUID]:
    if not 1 <= len(refs) <= MAX_FILES or not all(isinstance(ref, str) and re.fullmatch(REF, ref) for ref in refs):
        raise notes.Unavailable
    try:
        return [UUID(ref.split("/")[0]) for ref in refs]
    except ValueError:
        raise notes.Unavailable from None


def verify(db: Session, owner: UUID, refs: list[str]) -> None:
    """Recheck owner, file identity and bytes without running a parser twice."""
    current = [f"{key}/{revision}" for key, _, _, revision, _ in _files(db, owner, _ids(refs))]
    if current != refs:
        raise notes.Unavailable


def selected(db: Session, owner: UUID, refs: list[str]) -> list[Text]:
    return load(db, owner, _ids(refs), refs)


def excerpt(text: Text, line: int, start: int, page: int | None = None) -> dict:
    if text.pdf != (page is not None) or (page is not None and not 1 <= page <= len(text.pages)):
        raise notes.Unavailable
    lines = text.pages[(page or 1) - 1]
    if not 1 <= line <= len(lines) or not 0 <= start < len(lines[line - 1]):
        raise notes.Unavailable
    value = lines[line - 1]
    return dict(text=value[start:start + EXCERPT], before=start > 0, after=len(value) > start + EXCERPT)


def search(texts: list[Text], request: Search) -> dict:
    pattern = re.compile(re.escape(request.query), re.IGNORECASE)
    hits, sources = [], []
    skipped = {f"D{slot}": [p for p, lines in enumerate(doc.pages, 1) if not lines]
               for slot, doc in enumerate(texts, 1) if doc.pdf and not all(doc.pages)}
    result = dict(hits=hits, document_sources=sources, next_offset=None, skipped_pages=skipped)
    remaining = request.offset
    for slot, text in enumerate(texts, 1):
        for number, lines in enumerate(text.pages, 1):
            page = number if text.pdf else None
            for line, value in enumerate(lines, 1):
                match = pattern.search(value)
                if not match:
                    continue
                if remaining:
                    remaining -= 1
                    continue
                if len(hits) == MAX_HITS:
                    result["next_offset"] = request.offset + MAX_HITS
                    return result
                start = max(0, match.start() - 120)
                source = Source(document_id=text.id, title=text.title, slot=slot, page=page,
                                line=line, start=start, revision=text.revision)
                hits.append(dict(title=text.title, citation=source.citation, **excerpt(text, line, start, page)))
                sources.append(source.model_dump(mode="json"))
    if not hits:
        result["message"] = INSUFFICIENT
    return result


def cited_answer(answer: str, calls: list[dict]) -> str:
    """Prevent uncited guesses when retrieval failed, was skipped or found no evidence."""
    evidence = set()
    failed = False
    partial = False
    for call in calls:
        if call["name"] != "documents_search":
            continue
        result = call["result"]
        if not result.get("success"):
            failed = True
        partial |= bool(result.get("skipped_pages"))
        for ref in result.get("document_sources", []):
            evidence.add(Source.model_validate(ref).citation)
    cited = set(re.findall(r"\[D\d+(?::P\d+)?:L\d+\]", answer))
    if not evidence:
        answer = INSUFFICIENT + (" Search failed. Check document access and try again." if failed else "")
    elif not cited or not cited.issubset(evidence):
        answer = INSUFFICIENT + " The response did not provide valid line references."
    if partial:
        answer += "\n\nSome PDF pages had no searchable text. Scanned pages may need OCR."
    return answer
