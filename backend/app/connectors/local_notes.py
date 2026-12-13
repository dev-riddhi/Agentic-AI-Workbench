"""Bounded reads of operator-managed, trusted local folders."""

from dataclasses import dataclass
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PROVIDER = "local_notes"
MAX_BYTES = 128 * 1024
MAX_ENTRIES = 2048
MAX_FILES = 256
MAX_DEPTH = 8
MAX_GRANT = 32
MAX_CHARS = 2400
DIGEST = "^[0-9a-f]{64}$"


class Unavailable(Exception):
    """Hide host paths and distinguish stale references from empty results."""


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(max_length=120, description="Literal search. Use an empty string to list notes.")
    offset: int = Field(default=0, ge=0, lt=MAX_GRANT)


class Read(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    note_id: str = Field(pattern=DIGEST)
    revision: str = Field(pattern=DIGEST)
    line: int = Field(default=1, ge=1, le=MAX_BYTES + 1)


class Source(BaseModel):
    connection_id: UUID
    note_id: str = Field(pattern=DIGEST)
    title: str
    revision: str = Field(pattern=DIGEST)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)


def approved(owner: UUID) -> dict[str, Path]:
    default = Path(__file__).resolve().parents[2] / "database" / "notes-folders.json"
    try:
        config = json.loads(Path(os.getenv("WORKBENCH_NOTES_CONFIG", default)).read_text("utf-8-sig"))
        return {
            key: Path(value) for key, value in config[str(owner)].items()
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}", key)
            and isinstance(value, str) and Path(value).is_absolute()
            and not value.startswith(("\\\\", "//"))
        }
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return {}


def blocked(path: Path, info: os.stat_result) -> bool:
    flags = stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_HIDDEN
    return (path.name.startswith(".") or stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0) & flags))


def resolve(owner: UUID, alias: str, binding: str | None = None) -> tuple[Path, str]:
    try:
        folder = approved(owner)[alias]
        root = folder.resolve(strict=True)
        info = folder.lstat()
        if (root == root.parent or root != folder or blocked(folder, info)
                or not stat.S_ISDIR(info.st_mode)):
            raise Unavailable
        key = sha256(f"{root}:{info.st_dev}:{info.st_ino}".encode()).hexdigest()
        if binding is not None and key != binding:
            raise Unavailable
        return root, key
    except (OSError, RuntimeError, KeyError, ValueError) as exc:
        raise Unavailable from exc


def read_bytes(path: Path, limit: int) -> bytes:
    """Read a single regular, unlinked workspace file within its format limit."""
    try:
        info = path.lstat()
        if (blocked(path, info) or not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1 or path.resolve(strict=True) != path):
            raise Unavailable
        with path.open("rb") as handle:
            if not os.path.samestat(info, os.fstat(handle.fileno())):
                raise Unavailable
            raw = handle.read(limit + 1)
        if len(raw) > limit:
            raise Unavailable
        return raw
    except (OSError, RuntimeError, ValueError) as exc:
        raise Unavailable from exc


def decode(raw: bytes) -> list[str]:
    if b"\0" in raw:
        raise Unavailable
    try:
        return raw.decode("utf-8-sig").splitlines() or [""]
    except UnicodeDecodeError as exc:
        raise Unavailable from exc


@dataclass(frozen=True)
class Note:
    id: str
    title: str
    path: Path

    def content(self) -> tuple[list[str], str]:
        raw = read_bytes(self.path, MAX_BYTES)
        return decode(raw), sha256(raw).hexdigest()


def scan(root: Path, connection_id: UUID) -> tuple[dict[str, Note], bool]:
    """Walk at most MAX_ENTRIES entries. No request data becomes a path."""
    notes = {}
    pending = [(root, 0)]
    remaining = MAX_ENTRIES
    limited = False
    while pending:
        folder, depth = pending.pop()
        try:
            if folder.resolve(strict=True) != folder:
                raise Unavailable
            with os.scandir(folder) as entries:
                batch = list(islice(entries, remaining + 1))
        except (OSError, RuntimeError) as exc:
            raise Unavailable from exc
        if len(batch) > remaining:
            limited = True
            batch = batch[:remaining]
        remaining -= len(batch)
        for entry in sorted(batch, key=lambda e: e.name):
            path = Path(entry.path)
            try:
                # Windows DirEntry.stat can omit link counts.
                info = path.lstat()
            except OSError:
                limited = True
                continue
            if blocked(path, info):
                continue
            if stat.S_ISDIR(info.st_mode):
                if depth < MAX_DEPTH:
                    pending.append((path, depth + 1))
                else:
                    limited = True
            elif (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                  and path.suffix.lower() in {".md", ".txt"}):
                title = path.relative_to(root).as_posix()
                if info.st_size > MAX_BYTES or len(title) > 300 or not title.isprintable():
                    limited = True
                    continue
                if len(notes) >= MAX_FILES:
                    return notes, True
                key = sha256(f"{connection_id}/{title}".encode()).hexdigest()
                notes[key] = Note(key, title, path)
        if not remaining and pending:
            return notes, True
    return notes, limited


def search(notes: dict[str, Note], request: Search, bodies: bool) -> dict:
    matches = []
    skipped = False
    query = request.query.casefold()
    for note in notes.values():
        title_match = query in note.title.casefold()
        if not bodies:
            if title_match:
                matches.append(dict(note_id=note.id, title=note.title))
            continue
        try:
            lines, revision = note.content()
        except Unavailable:
            skipped = True
            continue
        line = None
        if query:
            line = next((i for i, value in enumerate(lines, 1) if query in value.casefold()), None)
        if title_match or line:
            matches.append(dict(note_id=note.id, title=note.title, revision=revision, line=line or 1))
    end = request.offset + 5
    return dict(matches=matches[request.offset:end], next_offset=end if len(matches) > end else None,
                skipped=skipped)


def read(connection_id: UUID, notes: dict[str, Note], request: Read) -> dict:
    note = notes.get(request.note_id)
    if note is None:
        raise Unavailable
    lines, revision = note.content()
    if request.revision != revision or request.line > len(lines):
        raise Unavailable
    block = "\n".join(lines[request.line - 1:request.line + 39])
    text = block[:MAX_CHARS]
    end = request.line + text.count("\n")
    source = Source(connection_id=connection_id, note_id=note.id, title=note.title, revision=revision,
                    line_start=request.line, line_end=end)
    return dict(source=source.model_dump(mode="json"), text=text,
                truncated=end < len(lines) or len(block) > len(text))
