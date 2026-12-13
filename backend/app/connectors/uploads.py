"""Read-only literal search over explicitly selected, revision-pinned uploads."""
from dataclasses import dataclass
from pathlib import Path
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import local_notes as notes
from app.tools.file.file_security import get_upload_dir
from database.models import Document

PROVIDER = "uploads"
MAX_FILES = 8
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
    line: int = Field(ge=1, le=notes.MAX_BYTES)
    start: int = Field(ge=0, le=notes.MAX_BYTES)

    @property
    def citation(self):
        return f"[D{self.slot}:L{self.line}]"


@dataclass(frozen=True)
class Text:
    id: UUID
    title: str
    revision: str
    lines: list[str]

    @property
    def ref(self):
        return f"{self.id}/{self.revision}"


def load(db: Session, owner: UUID, ids: list[UUID]) -> list[Text]:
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
    texts = []
    for key in ids:
        doc = documents[key]
        path = Path(doc.file_path)
        prefix, _, name = path.name.partition("_")
        if (path.parent != root or path.suffix.lower() not in {".md", ".txt"}
                or not re.fullmatch(r"[0-9a-f]{32}", prefix) or name != doc.name
                or not name.isprintable() or len(name) > 255 or ":" in name):
            raise notes.Unavailable
        lines, revision = notes.Note(str(key), doc.name, path).content()
        texts.append(Text(key, doc.name, revision, lines))
    return texts


def selected(db: Session, owner: UUID, refs: list[str]) -> list[Text]:
    if not 1 <= len(refs) <= MAX_FILES or not all(isinstance(ref, str) and re.fullmatch(REF, ref) for ref in refs):
        raise notes.Unavailable
    try:
        ids = [UUID(ref.split("/")[0]) for ref in refs]
    except ValueError:
        raise notes.Unavailable from None
    texts = load(db, owner, ids)
    if [doc.ref for doc in texts] != refs:
        raise notes.Unavailable
    return texts


def excerpt(text: Text, line: int, start: int) -> dict:
    if not 1 <= line <= len(text.lines) or not 0 <= start < len(text.lines[line - 1]):
        raise notes.Unavailable
    value = text.lines[line - 1]
    return dict(text=value[start:start + EXCERPT], before=start > 0, after=len(value) > start + EXCERPT)


def search(texts: list[Text], request: Search) -> dict:
    pattern = re.compile(re.escape(request.query), re.IGNORECASE)
    hits, sources = [], []
    remaining = request.offset
    for slot, text in enumerate(texts, 1):
        for line, value in enumerate(text.lines, 1):
            match = pattern.search(value)
            if not match:
                continue
            if remaining:
                remaining -= 1
                continue
            if len(hits) == MAX_HITS:
                return dict(hits=hits, document_sources=sources, next_offset=request.offset + MAX_HITS)
            start = max(0, match.start() - 120)
            source = Source(document_id=text.id, title=text.title, slot=slot,
                            line=line, start=start, revision=text.revision)
            hits.append(dict(title=text.title, citation=source.citation, **excerpt(text, line, start)))
            sources.append(source.model_dump(mode="json"))
    result = dict(hits=hits, document_sources=sources, next_offset=None)
    if not hits:
        result["message"] = INSUFFICIENT
    return result


def cited_answer(answer: str, calls: list[dict]) -> str:
    """Prevent uncited guesses when retrieval failed, was skipped or found no evidence."""
    evidence = set()
    failed = False
    for call in calls:
        if call["name"] != "documents_search":
            continue
        result = call["result"]
        if not result.get("success"):
            failed = True
        for ref in result.get("document_sources", []):
            evidence.add(Source.model_validate(ref).citation)
    if not evidence:
        return INSUFFICIENT + (" Search failed. Check document access and try again." if failed else "")
    cited = set(re.findall(r"\[D\d+:L\d+\]", answer))
    if not cited or not cited.issubset(evidence):
        return INSUFFICIENT + " The response did not provide valid line references."
    return answer
