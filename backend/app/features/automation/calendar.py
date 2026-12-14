"""Owner-only title changes on the primary calendar. Never register these as agent tools."""
from datetime import datetime, timedelta, timezone
import re

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.connectors import consent, google_oauth as google
from app.features.automation.drafts import HEADER, digest
from database.models import Connection

PROVIDER = "calendar_edit"
EVENTS = google.CALENDAR_API + "/calendars/primary/events"
FIELDS = ("id,etag,summary,start,end,status,eventType,organizer(self,email),attendees(email),"
          "attendeesOmitted,recurrence,recurringEventId,locked,privateCopy")
ID = r"^[a-z0-9]{5,128}$"
ETAG = r'^"[A-Za-z0-9_-]{1,150}"$'


class Rename(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    event: str = Field(pattern=ID)
    etag: str = Field(pattern=ETAG)
    title: str = Field(min_length=1, max_length=180, pattern=HEADER)

    @field_validator("title")
    @classmethod
    def title_is_literal(cls, value):
        if not value.strip():
            raise ValueError("Choose a title")
        return value


def account(db, owner, connection):
    item = db.scalar(select(Connection).filter_by(id=connection, owner_id=owner, provider=PROVIDER)
                     .execution_options(populate_existing=True))
    if not item:
        raise HTTPException(404, "Calendar editing account unavailable.")
    return item


def details(row, email):
    """Restrict changes to ordinary events without guests or recurrence starting within 30 days."""
    try:
        start = datetime.fromisoformat(row["start"]["dateTime"])
        end = datetime.fromisoformat(row["end"]["dateTime"])
        organizer = row["organizer"]
        now = datetime.now(timezone.utc)
        if (not now < start <= now + timedelta(days=30) or end <= start
                or not re.fullmatch(ID, row["id"]) or not re.fullmatch(ETAG, row["etag"])
                or row["status"] != "confirmed" or row["eventType"] != "default"
                or organizer["self"] is not True or organizer["email"] != email
                or any(row.get(key) for key in ("attendees", "attendeesOmitted", "recurrence",
                                                "recurringEventId", "locked", "privateCopy"))
                or not re.fullmatch(HEADER, row["summary"]) or len(row["summary"]) > 300):
            return None
        return dict(event=row["id"], etag=row["etag"], before=row["summary"],
                    start=start.isoformat(), end=end.isoformat())
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
        return None


class Editor:
    def __init__(self, db, item):
        self.email = google.credentials(item)["email"]
        self.headers = {"Authorization": "Bearer " + google.access_token(item)}
        if db.is_modified(item):
            db.commit()

    def upcoming(self):
        now = datetime.now(timezone.utc)
        result = google.request("GET", EVENTS, headers=self.headers, params=dict(
            timeMin=now.isoformat(), timeMax=(now + timedelta(days=30)).isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=50, eventTypes="default",
            fields=f"items({FIELDS}),nextPageToken"))
        rows = result.get("items", [])
        if not isinstance(rows, list) or len(rows) > 50:
            raise consent.Unavailable("Unexpected calendar response.")
        return dict(events=[event for row in rows if (event := details(row, self.email))],
                    limited=bool(result.get("nextPageToken")))

    def current(self, event):
        if not re.fullmatch(ID, event):
            raise consent.Missing("Invalid event selection.")
        data = google.request("GET", EVENTS + "/" + event, headers=self.headers, params={"fields": FIELDS})
        result = details(data, self.email)
        if not result or result["event"] != event:
            raise consent.Missing("Event no longer eligible. Choose another event.")
        return result

    def prepare(self, change, connection):
        observed = self.current(change.event)
        if observed["etag"] != change.etag or observed["before"] == change.title:
            raise HTTPException(409, "Event changed or title unchanged. Refresh the event list.")
        return dict(**observed, title=change.title, account=self.email, connection=str(connection))

    def apply(self, payload):
        # The durable claim is already committed. Do not retry any ambiguous outcome.
        try:
            result = google.request("PATCH", EVENTS + "/" + payload["event"],
                                    headers={**self.headers, "If-Match": payload["etag"]},
                                    params={"sendUpdates": "none", "fields": "id,summary,etag"},
                                    json={"summary": payload["title"]})
            etag = result.get("etag")
            if (result.get("id") == payload["event"] and result.get("summary") == payload["title"]
                    and isinstance(etag, str) and re.fullmatch(ETAG, etag) and etag != payload["etag"]):
                return "applied", etag
        except google.PreconditionFailed:
            return "stale", None
        except consent.Unavailable:
            pass
        return "uncertain", None


def key(payload):
    return digest(PROVIDER, payload["account"], payload["event"], payload["etag"])
