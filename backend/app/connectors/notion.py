"""Read explicitly selected Notion pages and data source rows."""
from dataclasses import dataclass
import re
from time import monotonic
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.connectors import notion_oauth as oauth
from app.connectors.consent import Missing, Unavailable
from database.models import Connection

PROVIDER = "notion"
ID = r"^[a-f0-9]{32}$"
REF = r"^(?:[a-f0-9]{32}/)?[a-f0-9]{32}$"
EDITED = r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z$"
MAX_PAGES = 6
PAGE_SIZE = 2
TEXT = {"paragraph", "heading_1", "heading_2", "heading_3", "heading_4", "bulleted_list_item",
        "numbered_list_item", "to_do", "toggle", "code", "quote", "callout"}
CONTAINERS = {"column", "column_list", "table"}


class Search(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    query: str = Field(default="", max_length=120, description="Literal text. Empty lists approved titles.")
    page: int = Field(default=1, ge=1, le=MAX_PAGES // PAGE_SIZE)


class Read(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    page_id: str = Field(pattern=ID)
    edited: str = Field(pattern=EDITED)
    line: int = Field(default=1, ge=1, le=100_001)


class Source(BaseModel):
    page_id: str = Field(pattern=ID)
    block_id: str = Field(pattern=ID)
    edited: str = Field(pattern=EDITED)
    title: str = Field(max_length=200)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)


@dataclass(frozen=True)
class Selection:
    page_id: str
    source: str | None

    @classmethod
    def parse(cls, ref: str):
        if not re.fullmatch(REF, ref):
            raise Missing("Invalid Notion selection.")
        source, _, key = ref.rpartition("/")
        return cls(key, source or None)


def _id(value) -> str:
    try:
        return UUID(str(value)).hex
    except ValueError:
        raise Missing("Notion resource unavailable.") from None


def _text(rich: list) -> str:
    return "".join(item.get("plain_text") or "" for item in rich)


def _entry(row: dict) -> dict:
    if row.get("in_trash") or row.get("archived"):
        raise Missing("Notion resource in trash.")
    key = _id(row.get("id"))
    if row.get("object") == "data_source":
        title = _text(row.get("title", []))
        return dict(id=key, name=title[:200] or "Untitled database", kind="database")
    if row.get("object") != "page":
        raise Missing("Unsupported Notion resource.")
    parent = row.get("parent", {})
    if parent.get("type") == "data_source_id":
        source = _id(parent.get("data_source_id"))
    elif parent.get("type") in {"page_id", "workspace", "block_id"}:
        source = None
    else:
        raise Missing("Unknown Notion parent.")
    title = next((_text(p.get("title", [])) for p in row.get("properties", {}).values()
                  if p.get("type") == "title"), "")
    return dict(id=key, name=title[:200] or "Untitled page", kind="row" if source else "page",
                ref=f"{source}/{key}" if source else key)


class Workspace:
    def __init__(self, db: Session, item: Connection):
        self.db, self.item = db, item
        self.token = oauth.credentials(item)["access"]
        self.deadline = monotonic() + 18
        self.renewed = False

    def _request(self, method, path, **kwargs):
        if monotonic() >= self.deadline:
            raise Unavailable("Notion request timed out. Try a smaller selection.")
        try:
            return oauth.request(method, path, token=self.token, **kwargs)
        except oauth.Unauthorized:
            if self.renewed:
                raise
            self.renewed = True
            self.token = oauth.rotate(self.db, self.item, self.token)
            return oauth.request(method, path, token=self.token, **kwargs)

    def _source(self, source):
        entry = _entry(self._request("GET", "/data_sources/" + source))
        if entry["id"] != source or entry["kind"] != "database":
            raise Missing("Database unavailable.")

    def browse(self, source: str | None, query: str, cursor: str | None):
        params = dict(page_size=25)
        if cursor:
            params["start_cursor"] = cursor
        if source:
            self._source(source)
            params["result_type"] = "page"
            path = f"/data_sources/{source}/query"
        else:
            path = "/search"
            if query:
                params["query"] = query
        data = self._request("POST", path, json=params)
        entries = []
        for row in data.get("results", []):
            try:
                entry = _entry(row)
                if source and not entry.get("ref", "").startswith(source + "/"):
                    continue
                entries.append(entry)
            except Missing:
                continue
        return dict(entries=entries, next_cursor=data.get("next_cursor") if data.get("has_more") else None)

    def check(self, selected: Selection) -> dict:
        if selected.source:
            self._source(selected.source)
        row = self._request("GET", "/pages/" + selected.page_id)
        entry = _entry(row)
        edited = row.get("last_edited_time", "")
        if (entry.get("kind") == "database" or entry["id"] != selected.page_id
                or Selection.parse(entry["ref"]) != selected or not re.fullmatch(EDITED, edited)):
            raise Missing("Notion page moved or unavailable.")
        return dict(entry, edited=edited)

    def _lines(self, selected: Selection, entry: dict):
        # Only traverse supported blocks owned by this exact parent. In particular,
        # never cross child pages, databases, synced blocks or linked content.
        lines = []
        calls = count = characters = 0
        partial = False

        def visit(parent, depth):
            nonlocal calls, count, characters, partial
            params = {"page_size": 50}
            while True:
                if calls >= 5 or depth > 3 or count >= 100 or characters >= 100_000:
                    partial = True
                    return
                calls += 1
                data = self._request("GET", f"/blocks/{parent}/children", params=params)
                for block in data.get("results", []):
                    if count >= 100 or characters >= 100_000:
                        partial = True
                        return
                    count += 1
                    kind = block.get("type")
                    if block.get("in_trash") or block.get("object") != "block":
                        continue
                    if kind not in TEXT and kind not in CONTAINERS and kind != "table_row":
                        partial = True
                        continue
                    owner = block.get("parent", {})
                    if _id(owner.get("page_id") or owner.get("block_id")) != parent:
                        raise Missing("Notion block moved. Search again.")
                    key = _id(block.get("id"))
                    body = block.get(kind, {})
                    if kind == "table_row":
                        text = " | ".join(_text(cell) for cell in body.get("cells", []))
                    else:
                        text = _text(body.get("rich_text", []))
                        if kind == "to_do":
                            text = ("[x] " if body.get("checked") else "[ ] ") + text
                    if text:
                        chunk = text[:100_000 - characters]
                        characters += len(chunk)
                        partial |= len(chunk) < len(text)
                        lines.extend((key, line) for line in chunk.splitlines())
                    if block.get("has_children"):
                        visit(key, depth + 1)
                if not data.get("has_more"):
                    break
                params = dict(page_size=50, start_cursor=data.get("next_cursor"))

        visit(selected.page_id, 0)
        if self.check(selected) != entry:
            raise Missing("Notion page changed during retrieval. Search again.")
        return lines, partial

    def search(self, refs: list[str], request: Search, bodies: bool):
        offset = (request.page - 1) * PAGE_SIZE
        matches, skipped = [], False
        query = request.query.casefold()
        for ref in refs[offset:offset + PAGE_SIZE]:
            try:
                selected = Selection.parse(ref)
                entry = self.check(selected)
                line = None
                if bodies and query:
                    lines, partial = self._lines(selected, entry)
                    skipped |= partial
                    line = next((i for i, (_, value) in enumerate(lines, 1) if query in value.casefold()), None)
                if line or query in entry["name"].casefold():
                    matches.append(dict(page_id=entry["id"], title=entry["name"],
                                        edited=entry["edited"], line=line or 1))
            except Missing:
                skipped = True
        return dict(matches=matches, skipped=skipped,
                    next_page=request.page + 1 if offset + PAGE_SIZE < len(refs) else None)

    def read(self, selected: Selection, request: Read):
        entry = self.check(selected)
        if request.edited != entry["edited"]:
            raise Missing("Notion page changed. Search again.")
        lines, partial = self._lines(selected, entry)
        if not lines:
            return dict(text="", truncated=partial)
        if request.line > len(lines):
            raise Missing("Line unavailable.")
        start = request.line - 1
        block = "\n".join(value for _, value in lines[start:start + 40])
        text = block[:2400]
        end = request.line + text.count("\n")
        source = Source(page_id=entry["id"], block_id=lines[start][0], title=entry["name"],
                        edited=entry["edited"], line_start=request.line, line_end=end)
        return dict(source=source.model_dump(), text=text,
                    truncated=partial or end < len(lines) or len(block) > len(text))
