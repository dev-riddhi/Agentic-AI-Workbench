"""Read-only retrieval over explicitly selected, revision-pinned uploads."""
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import monotonic
import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import document_index, local_notes as notes, pdf_text, pdf_worker
from app.tools.file.file_security import get_upload_dir
from database.models import Document

PROVIDER = "uploads"
MAX_FILES = 8
PDF_FORMAT = f"pdf-v1:{version('pypdf')}\0".encode()
DOCX_FORMAT = b"docx-body-v1\0"
MAX_HITS = 8
EXCERPT = 400
REF = r"^[0-9a-f-]{36}/[0-9a-f]{64}(?:/ocr/[0-9a-f]{64})?$"
INSUFFICIENT = "Insufficient evidence in the selected documents."


class Search(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=120, description="Text to find in the selected files.")
    mode: Literal["literal", "ranked", "semantic"] = "literal"
    offset: int = Field(default=0, ge=0, le=MAX_FILES * notes.MAX_BYTES)


class Source(BaseModel):
    document_id: UUID
    title: str = Field(max_length=255)
    revision: str = Field(pattern=notes.DIGEST)
    ocr_revision: str | None = Field(default=None, pattern=notes.DIGEST)
    recognized: bool = False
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
    owner: UUID
    ocr_revision: str | None = None
    recognized: tuple[int, ...] = ()

    @property
    def pdf(self):
        return self.title.lower().endswith(".pdf")

    @property
    def ref(self):
        suffix = f"/ocr/{self.ocr_revision}" if self.ocr_revision else ""
        return f"{self.id}/{self.revision}{suffix}"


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
        if (path.parent != root or path.suffix.lower() not in {".md", ".txt", ".pdf", ".docx"}
                or not re.fullmatch(r"[0-9a-f]{32}", prefix) or name != doc.name
                or not name.isprintable() or len(name) > 255 or ":" in name):
            raise notes.Unavailable
        kind = path.suffix.lower()
        format_tag = {".pdf": PDF_FORMAT, ".docx": DOCX_FORMAT}.get(kind, b"")
        raw = notes.read_bytes(path, pdf_worker.MAX_BYTES if format_tag else notes.MAX_BYTES)
        digest = sha256(format_tag)
        digest.update(raw)
        yield key, name, raw, digest.hexdigest(), kind


def load(db: Session, owner: UUID, ids: list[UUID], refs: list[str] | None = None,
         *, ocr: bool = False, deadline: float | None = None) -> list[Text]:
    if refs is not None and len(refs) != len(ids):
        raise notes.Unavailable
    if deadline is None:
        deadline = monotonic() + pdf_text.BATCH_SECONDS
    texts = []
    for key, name, raw, revision, kind in _files(db, owner, ids):
        expected = refs[len(texts)] if refs is not None else None
        if expected is not None and expected.split("/ocr/")[0] != f"{key}/{revision}":
            raise notes.Unavailable
        # Only the owner can request OCR. Later agent reads follow that saved choice.
        use_ocr = "/ocr/" in expected if expected is not None else ocr
        ocr_revision = None
        recognized = []
        try:
            if kind == ".pdf" and use_ocr:
                pages, recognized = pdf_text.parse(raw, deadline, "ocr")
                encoded = json.dumps([pages, recognized], separators=(",", ":")).encode()
                ocr_revision = sha256(encoded).hexdigest()
            elif kind == ".pdf":
                pages = pdf_text.extract(raw, deadline)
            elif kind == ".docx":
                pages, _ = pdf_text.parse(raw, deadline, "docx")
            else:
                pages = [notes.decode(raw)]
        except pdf_text.Unavailable as exc:
            raise pdf_text.Unavailable(f"D{len(texts) + 1} · {exc}") from None
        text = Text(key, name, revision, pages, owner, ocr_revision, tuple(recognized))
        if expected is not None and text.ref != expected:
            raise notes.Unavailable
        texts.append(text)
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
    ids = _ids(refs)
    try:
        current = [f"{key}/{revision}" for key, _, _, revision, _ in _files(db, owner, ids)]
        if current != [ref.split("/ocr/")[0] for ref in refs]:
            raise notes.Unavailable
    except notes.Unavailable:
        # A concurrent deletion may have raced an index build.
        for key in ids:
            document_index.forget(key)
        raise


def selected(db: Session, owner: UUID, refs: list[str], *, deadline: float | None = None) -> list[Text]:
    return load(db, owner, _ids(refs), refs, deadline=deadline)


def excerpt(text: Text, line: int, start: int, page: int | None = None) -> dict:
    if text.pdf != (page is not None) or (page is not None and not 1 <= page <= len(text.pages)):
        raise notes.Unavailable
    lines = text.pages[(page or 1) - 1]
    if not 1 <= line <= len(lines) or not 0 <= start < len(lines[line - 1]):
        raise notes.Unavailable
    value = lines[line - 1]
    return dict(text=value[start:start + EXCERPT], before=start > 0, after=len(value) > start + EXCERPT)


def literal(texts, query):
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    for slot, text in enumerate(texts, 1):
        for number, lines in enumerate(text.pages, 1):
            for line, value in enumerate(lines, 1):
                match = pattern.search(value)
                if match:
                    yield slot, number, line, max(0, match.start() - 120), True


def search(texts: list[Text], request: Search) -> dict:
    hits, sources = [], []
    skipped = {f"D{slot}": [p for p, lines in enumerate(doc.pages, 1) if not lines]
               for slot, doc in enumerate(texts, 1) if doc.pdf and not all(doc.pages)}
    candidates = literal(texts, request.query)
    limited = False
    if request.mode != "literal":
        candidates, limited = document_index.rank(texts, request.query, request.mode == "semantic")
    result = dict(hits=hits, document_sources=sources, next_offset=None, skipped_pages=skipped,
                  mode=request.mode, limited=limited)
    for index, (slot, number, line, start, lexical) in enumerate(candidates):
        if index < request.offset:
            continue
        if len(hits) == MAX_HITS:
            result["next_offset"] = request.offset + MAX_HITS
            return result
        text = texts[slot - 1]
        page = number if text.pdf else None
        source = Source(document_id=text.id, title=text.title, slot=slot, page=page,
                        line=line, start=start, revision=text.revision,
                        ocr_revision=text.ocr_revision, recognized=number in text.recognized)
        hits.append(dict(title=text.title, citation=source.citation, recognized=source.recognized,
                         related=not lexical, **excerpt(text, line, start, page)))
        sources.append(source.model_dump(mode="json"))
    if not hits:
        result["message"] = INSUFFICIENT
    return result


def cited_answer(answer: str, calls: list[dict]) -> str:
    """Prevent uncited guesses when retrieval failed, was skipped or found no evidence."""
    evidence = set()
    failed = False
    partial = False
    recognized = set()
    for call in calls:
        if call["name"] != "documents_search":
            continue
        result = call["result"]
        if not result.get("success"):
            failed = True
        partial |= bool(result.get("skipped_pages"))
        for ref in result.get("document_sources", []):
            source = Source.model_validate(ref)
            evidence.add(source.citation)
            if source.recognized:
                recognized.add(source.citation)
    cited = set(re.findall(r"\[D\d+(?::P\d+)?:L\d+\]", answer))
    if not evidence:
        answer = INSUFFICIENT + (" Search failed. Check document access and try again." if failed else "")
    elif not cited or not cited.issubset(evidence):
        answer = INSUFFICIENT + " The response did not provide valid line references."
    if cited & recognized and evidence.issuperset(cited):
        answer += "\n\nSome cited lines use OCR. Check them against the original pages."
    if partial:
        answer += "\n\nSome PDF pages had no searchable text. Scanned pages may need OCR."
    return answer
