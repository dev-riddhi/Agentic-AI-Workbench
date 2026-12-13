"""Read-only Gmail adapter. The model cannot supply a remote query or URL."""
from base64 import b64decode
import re
from time import monotonic

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.connectors import google_oauth as oauth
from app.connectors.google_oauth import Unavailable
from database.models import Connection

PROVIDER = "gmail"
ID = r"^[a-fA-F0-9]{1,64}$"
LABEL = r"^(INBOX|Label_[0-9]+)$"
MAX_PAGE = 3
PAGE_SIZE = 5
MAX_MESSAGES = 5


class Search(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    query: str = Field(default="", max_length=100, description="Local subject or sender filter for this page")
    page: int = Field(default=1, ge=1, le=MAX_PAGE)


class Read(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    thread_id: str = Field(pattern=ID)


def _header(part: dict, name: str) -> str:
    for header in part.get("headers", []):
        if header.get("name", "").casefold() == name:
            return " ".join(header.get("value", "").split())[:160]
    return ""


def _plain(part: dict, depth=0) -> str:
    """Select a single inline text/plain alternative. Never resolve an attachment ID."""
    if (depth > 6 or part.get("filename") or "attachment" in _header(part, "content-disposition").lower()):
        return ""
    mime = part.get("mimeType", "").lower()
    if mime.startswith("multipart/"):
        for child in part.get("parts", [])[:16]:
            if text := _plain(child, depth + 1):
                return text
    body = part.get("body", {})
    if mime != "text/plain" or body.get("attachmentId") or not body.get("data"):
        return ""
    try:
        raw = b64decode(body["data"] + "===", altchars=b"-_")
        return raw.decode("utf-8", errors="replace").strip()
    except (ValueError, TypeError):
        return ""


def _allowed(message: dict, label: str) -> bool:
    labels = set(message.get("labelIds", []))
    return label in labels and labels.isdisjoint({"SPAM", "TRASH", "DRAFT"})


class Mailbox:
    def __init__(self, db: Session, item: Connection):
        self.deadline = monotonic() + 16
        self.token = oauth.access_token(item)
        if db.is_modified(item):
            db.commit()  # Persist a rotated refresh token before making further requests.

    def _get(self, path: str, **params) -> dict:
        if monotonic() >= self.deadline:
            raise Unavailable("Gmail request timed out. Try again.")
        return oauth.request("GET", oauth.API + path, params=params,
                             headers={"Authorization": "Bearer " + self.token})

    def labels(self) -> list[dict]:
        data = self._get("/labels", fields="labels(id,name,type)")
        labels = [dict(id=row["id"], name=row["name"][:128]) for row in data.get("labels", [])
                  if re.fullmatch(LABEL, row.get("id", "")) and row.get("name")]
        return sorted(labels, key=lambda row: (row["id"] != "INBOX", row["name"].casefold()))

    def search(self, label: str, query: Search) -> dict:
        params = dict(labelIds=label, maxResults=PAGE_SIZE, fields="messages(id),nextPageToken")
        for page in range(1, query.page + 1):
            data = self._get("/messages", **params)
            if page < query.page:
                if not data.get("nextPageToken"):
                    return dict(matches=[], next_page=None, truncated=False)
                params["pageToken"] = data["nextPageToken"]
        matches = {}
        for row in data.get("messages", [])[:PAGE_SIZE]:
            key = row.get("id", "")
            if not re.fullmatch(ID, key):
                continue
            message = self._get("/messages/" + key, format="metadata", metadataHeaders=["Subject", "From", "Date"],
                                fields="id,threadId,labelIds,payload(headers)")
            thread = message.get("threadId", "")
            if message.get("id") != key or not re.fullmatch(ID, thread) or not _allowed(message, label):
                continue
            headers = message.get("payload", {})
            subject = _header(headers, "subject") or "(No subject)"
            sender = _header(headers, "from")
            if query.query.casefold() in (subject + " " + sender).casefold():
                matches.setdefault(thread, dict(thread_id=thread, subject=subject, sender=sender,
                                                date=_header(headers, "date")))
        more = bool(data.get("nextPageToken"))
        return dict(matches=list(matches.values()), next_page=query.page + 1 if more and query.page < MAX_PAGE else None,
                    truncated=more and query.page == MAX_PAGE)

    def thread(self, label: str, key: str, *, verify_only=False) -> dict:
        if not re.fullmatch(ID, key):
            raise Unavailable("Invalid thread.")
        # A thread can contain replies that were never in the approved label.
        # Fetch IDs and labels first, then request only eligible message bodies.
        data = self._get("/threads/" + key, format="metadata", fields="id,messages(id,threadId,labelIds)")
        allowed = [m["id"] for m in data.get("messages", [])
                   if m.get("threadId") == key and re.fullmatch(ID, m.get("id", "")) and _allowed(m, label)]
        if data.get("id") != key or not allowed:
            raise oauth.Missing("Thread unavailable in this label. Refresh the selection.")
        if verify_only:
            return {}
        messages = []
        truncated = len(allowed) > MAX_MESSAGES
        for message_id in allowed[-MAX_MESSAGES:]:
            message = self._get("/messages/" + message_id, format="full", fields="id,threadId,labelIds,payload")
            if (message.get("id") != message_id or message.get("threadId") != key
                    or not _allowed(message, label)):
                raise Unavailable("Thread labels changed. Refresh the selection.")
            part = message.get("payload", {})
            text = _plain(part)
            truncated |= len(text) > 1200
            messages.append(dict(subject=_header(part, "subject"), sender=_header(part, "from"),
                                 date=_header(part, "date"), text=text[:1200] or None))
        return dict(thread_id=key, messages=messages, truncated=truncated)
