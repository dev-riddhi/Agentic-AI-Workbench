"""On-demand, read-only access to a bounded selection of Drive files."""
from dataclasses import dataclass
import re
from time import monotonic

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.connectors import google_oauth as oauth
from app.connectors.google_oauth import Missing, Unavailable
from database.models import Connection

PROVIDER = "drive"
ID = r"^[A-Za-z0-9_-]{1,180}$"
VERSION = r"^[0-9]{1,20}$"
DOC = "application/vnd.google-apps.document"
FOLDER = "application/vnd.google-apps.folder"
FILES = (DOC, "text/plain", "text/markdown", "text/x-markdown")
FIELDS = "id,name,mimeType,version,parents,trashed,size,capabilities(canDownload)"
MAX_FILES = 6
MAX_BYTES = 256 * 1024
PAGE = 3
EXCERPT = 2400


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(default="", max_length=120, description="Literal text. Empty lists selected files.")
    page: int = Field(default=1, ge=1, le=MAX_FILES // PAGE)


class Read(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    file_id: str = Field(pattern=ID)
    version: str = Field(pattern=VERSION)
    line: int = Field(default=1, ge=1, le=MAX_BYTES + 1)


class Source(BaseModel):
    file_id: str = Field(pattern=ID)
    version: str = Field(pattern=VERSION)
    title: str = Field(max_length=200)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)


@dataclass(frozen=True)
class Selection:
    file_id: str
    parent: str | None = None

    @classmethod
    def parse(cls, ref: str):
        folder, sep, key = ref.partition("/")
        if not re.fullmatch(ID, folder) or (sep and not re.fullmatch(ID, key)):
            raise Missing("Invalid Drive selection.")
        return cls(key, folder) if sep else cls(folder)


def _paragraphs(content: list, depth=0):
    if depth > 8:
        raise Unavailable("Document nesting exceeds the reader limit.")
    for block in content:
        if "paragraph" in block:
            yield "".join(element.get("textRun", {}).get("content", "")
                          for element in block["paragraph"].get("elements", []))
        for row in block.get("table", {}).get("tableRows", []):
            for cell in row.get("tableCells", []):
                yield from _paragraphs(cell.get("content", []), depth + 1)


def _tabs(tabs: list, depth=0):
    if depth > 8:
        raise Unavailable("Too many nested document tabs.")
    for tab in tabs:
        yield f"[{tab.get('title', 'Tab')}]\n"
        yield from _paragraphs(tab.get("documentTab", {}).get("body", {}).get("content", []))
        yield from _tabs(tab.get("childTabs", []), depth + 1)


def _entry(row: dict) -> dict:
    kind = row.get("mimeType")
    key = row.get("id", "")
    if (not re.fullmatch(ID, key) or row.get("trashed") is not False
            or kind not in (*FILES, FOLDER)):
        raise Missing("Unsupported or unavailable Drive file.")
    if kind != FOLDER:
        if (not row.get("capabilities", {}).get("canDownload")
                or not re.fullmatch(VERSION, row.get("version", ""))
                or (kind != DOC and int(row.get("size", "0")) > MAX_BYTES)):
            raise Missing("File too large or downloads unavailable.")
    return dict(id=key, name=row.get("name", "")[:200], kind="folder" if kind == FOLDER
                else "doc" if kind == DOC else "text")


class Drive:
    def __init__(self, db: Session, item: Connection):
        self.deadline = monotonic() + 18
        self.headers = {"Authorization": "Bearer " + oauth.access_token(item)}
        if db.is_modified(item):
            db.commit()

    def _get(self, url, *, media=False, **params):
        if monotonic() >= self.deadline:
            raise Unavailable("Drive request timed out. Try a smaller selection.")
        return oauth.request("GET", url, headers=self.headers, params=params, media=media)

    def browse(self, parent: str, cursor: str | None):
        if not re.fullmatch(ID, parent):
            raise Missing("Unknown folder.")
        if parent != "root":
            self._folder(parent)
        kinds = " or ".join(f"mimeType = '{kind}'" for kind in (FOLDER, *FILES))
        params = dict(q=f"'{parent}' in parents and trashed = false and ({kinds})",
                      spaces="drive", orderBy="folder,name_natural", pageSize=30,
                      fields=f"nextPageToken,incompleteSearch,files({FIELDS})")
        if cursor:
            params["pageToken"] = cursor
        data = self._get(oauth.DRIVE_API + "/files", **params)
        entries = []
        skipped = bool(data.get("incompleteSearch"))
        for row in data.get("files", []):
            try:
                if parent != "root" and parent not in row.get("parents", []):
                    raise Missing
                entries.append(_entry(row))
            except Missing:
                skipped = True
        return dict(entries=entries, next_cursor=data.get("nextPageToken"), skipped=skipped)

    def _metadata(self, key):
        row = self._get(oauth.DRIVE_API + "/files/" + key, fields=FIELDS)
        if row.get("id") != key:
            raise Missing("Drive resource changed.")
        return row

    def _folder(self, key):
        if _entry(self._metadata(key))["kind"] != "folder":
            raise Missing("Folder unavailable.")

    def check(self, selection: Selection):
        if selection.parent:
            self._folder(selection.parent)
        row = self._metadata(selection.file_id)
        entry = _entry(row)
        if (entry["kind"] == "folder"
                or selection.parent and selection.parent not in row.get("parents", [])):
            raise Missing("File moved outside the selected folder.")
        return dict(**entry, version=row["version"])

    def _lines(self, selection: Selection, entry: dict) -> list[str]:
        key = selection.file_id
        if entry["kind"] == "doc":
            doc = self._get("https://docs.googleapis.com/v1/documents/" + key,
                            includeTabsContent="true", suggestionsViewMode="PREVIEW_WITHOUT_SUGGESTIONS")
            if doc.get("documentId") != key or not doc.get("tabs"):
                raise Missing("Document unavailable.")
            text = "".join(_tabs(doc["tabs"]))
        else:
            raw = self._get(oauth.DRIVE_API + "/files/" + key, media=True, alt="media")
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeError:
                raise Missing("Select a UTF-8 text file.") from None
        if len(text.encode()) > MAX_BYTES or "\0" in text:
            raise Missing("Unsupported text or document too large.")
        if self.check(selection) != entry:
            raise Missing("File changed during retrieval. Search again.")
        return text.splitlines() or [""]

    def search(self, refs: list[str], request: Search, bodies: bool):
        offset = (request.page - 1) * PAGE
        matches, skipped = [], False
        query = request.query.casefold()
        for ref in refs[offset:offset + PAGE]:
            try:
                selected = Selection.parse(ref)
                entry = self.check(selected)
                line = None
                if bodies and query:
                    lines = self._lines(selected, entry)
                    line = next((i for i, value in enumerate(lines, 1) if query in value.casefold()), None)
                if line or query in entry["name"].casefold():
                    matches.append(dict(file_id=entry["id"], title=entry["name"],
                                        version=entry["version"], line=line or 1))
            except Missing:
                skipped = True
        return dict(matches=matches, skipped=skipped,
                    next_page=request.page + 1 if offset + PAGE < len(refs) else None)

    def read(self, selected: Selection, request: Read):
        entry = self.check(selected)
        if entry["version"] != request.version:
            raise Missing("Drive version changed. Search again.")
        lines = self._lines(selected, entry)
        if request.line > len(lines):
            raise Missing("Line unavailable.")
        block = "\n".join(lines[request.line - 1:request.line + 39])
        text = block[:EXCERPT]
        end = request.line + text.count("\n")
        source = Source(file_id=entry["id"], version=entry["version"], title=entry["name"],
                        line_start=request.line, line_end=end)
        return dict(source=source.model_dump(), text=text, truncated=len(text) < len(block) or end < len(lines))
