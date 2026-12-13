"""Bounded Google Calendar agenda. Resolve saved calendar digests on the server."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import re
from time import monotonic
from urllib.parse import parse_qs, quote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.connectors import google_oauth as oauth
from app.connectors.consent import Missing, Unavailable
from database.models import Connection

PROVIDER = "calendar"
KEY = r"^[a-f0-9]{64}$"
MAX_CALENDARS = 3
MAX_EVENTS = 10
ROLES = ("reader", "writer", "writerWithoutPrivateAccess", "owner")
EID = r"^[A-Za-z0-9_-]{1,1024}={0,2}$"


class Agenda(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    day: int = Field(default=0, ge=0, le=6, description="Local day offset. Today is 0, tomorrow is 1.")


class Source(BaseModel):
    citation: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2} C[1-3]\.(?:[1-9]|10)$")
    eid: str = Field(pattern=EID)


@dataclass(frozen=True)
class Selection:
    keys: tuple[str, ...]
    days: int
    titles: bool

    def refs(self):
        mode = "titles" if self.titles else "times"
        return [f"{self.days}/{mode}/{key}" for key in self.keys]

    @classmethod
    def parse(cls, refs: list[str]):
        if 1 <= len(refs) <= MAX_CALENDARS:
            days, _, rest = refs[0].partition("/")
            mode = rest.partition("/")[0]
            keys = tuple(ref.rpartition("/")[2] for ref in refs)
            if (days in {"1", "3", "7"} and len(set(keys)) == len(keys)
                    and all(re.fullmatch(KEY, key) for key in keys)):
                choice = cls(keys, int(days), mode == "titles")
                if choice.refs() == refs:
                    return choice
        raise Missing("Calendar selection unavailable. Review access.")


@dataclass(frozen=True)
class Calendar:
    remote_id: str
    name: str
    zone: ZoneInfo


def _event_id(link):
    # Only a validated event token enters history. The UI builds the destination.
    if not isinstance(link, str) or len(link) > 2048:
        return None
    try:
        url = urlsplit(link)
        if (url.scheme == "https" and url.netloc in {"www.google.com", "calendar.google.com"}
                and url.path in {"/calendar/event", "/calendar/u/0/event"}):
            values = parse_qs(url.query).get("eid", [])
            if len(values) == 1 and re.fullmatch(EID, values[0]):
                return values[0]
    except ValueError:
        pass
    return None


def _interval(row, start, end):
    first, last = row["start"], row["end"]
    if "date" in first:
        # Google's all-day end date is exclusive.
        if date.fromisoformat(first["date"]) <= start.date() < date.fromisoformat(last["date"]):
            return {"all_day": True}
        return None
    a, b = (datetime.fromisoformat(part["dateTime"]) for part in (first, last))
    if a.tzinfo is None or b.tzinfo is None:
        raise ValueError("Missing offset")
    # Compare instants in UTC, including the repeated hour when daylight saving ends.
    a, b = a.astimezone(timezone.utc), b.astimezone(timezone.utc)
    if b <= a or b <= start or a >= end:
        return None
    return dict(start=max(a, start).astimezone(start.tzinfo).isoformat(),
                end=min(b, end).astimezone(start.tzinfo).isoformat(), clipped=a < start or b > end)


class Schedule:
    def __init__(self, db: Session, item: Connection):
        self.deadline = monotonic() + 18
        self.connection = item.id
        self.headers = {"Authorization": "Bearer " + oauth.access_token(item)}
        if db.is_modified(item):
            db.commit()

    def _get(self, path, **params):
        if monotonic() >= self.deadline:
            raise Unavailable("Calendar request timed out. Try fewer calendars.")
        data = oauth.request("GET", oauth.CALENDAR_API + path, headers=self.headers, params=params)
        cursor = data.get("nextPageToken")
        if (not isinstance(data.get("items", []), list)
                or cursor is not None and (not isinstance(cursor, str) or len(cursor) > 4096)):
            raise Unavailable("Unexpected Calendar response.")
        return data

    def calendars(self) -> tuple[dict[str, Calendar], bool]:
        found = {}
        params = dict(maxResults=100, minAccessRole="reader", showHidden=False,
                      fields="nextPageToken,items(id,summary,summaryOverride,timeZone,accessRole,deleted,hidden)")
        for _ in range(2):
            data = self._get("/users/me/calendarList", **params)
            for row in data.get("items", [])[:100]:
                if (not isinstance(row, dict) or row.get("accessRole") not in ROLES
                        or row.get("deleted") or row.get("hidden")):
                    continue
                key, zone = row.get("id"), row.get("timeZone")
                if (not isinstance(key, str) or not re.fullmatch(r"[^/\\\s?#]{1,512}", key)
                        or key in {".", "..", "primary"} or not isinstance(zone, str)
                        or not re.fullmatch(r"[a-zA-Z0-9_+/-]{1,100}", zone)):
                    continue
                try:
                    tz = ZoneInfo(zone)
                except (ValueError, ZoneInfoNotFoundError):
                    continue
                digest = sha256(f"{self.connection}/{key}/{zone}".encode()).hexdigest()
                name = row.get("summaryOverride") or row.get("summary") or "Untitled calendar"
                found[digest] = Calendar(key, str(name)[:160], tz)
            if not data.get("nextPageToken"):
                return found, False
            params["pageToken"] = data["nextPageToken"]
        return found, True

    def resolve(self, keys):
        found, limited = self.calendars()
        if any(key not in found for key in keys):
            if limited:
                raise Unavailable("Calendar list incomplete. Review the account.")
            raise Missing("Calendar access or time zone changed. Review the selection.")
        return [found[key] for key in keys]

    def agenda(self, choice: Selection, request: Agenda, now: datetime):
        if request.day >= choice.days:
            raise Unavailable("Day outside the selected window.")
        calendars = self.resolve(choice.keys)
        results, sources = [], []
        for slot, calendar in enumerate(calendars, 1):
            day = now.astimezone(calendar.zone).date() + timedelta(days=request.day)
            start = datetime.combine(day, time.min, calendar.zone)
            end = datetime.combine(day + timedelta(days=1), time.min, calendar.zone)
            fields = "status,start,end,visibility"
            if choice.titles:
                fields += ",summary,htmlLink"
            params = dict(timeMin=start.isoformat(), timeMax=end.isoformat(), timeZone=calendar.zone.key,
                          singleEvents=True, orderBy="startTime", showDeleted=False, maxResults=MAX_EVENTS,
                          fields=f"nextPageToken,items({fields})")
            path = "/calendars/" + quote(calendar.remote_id, safe="") + "/events"
            events, partial = [], False
            for _ in range(2):
                data = self._get(path, **params)
                for row in data.get("items", []):
                    if len(events) == MAX_EVENTS:
                        partial = True
                        break
                    if not isinstance(row, dict) or row.get("status") not in ("confirmed", "tentative"):
                        partial |= not isinstance(row, dict) or row.get("status") != "cancelled"
                        continue
                    try:
                        event = _interval(row, start, end)
                    except (KeyError, TypeError, ValueError, OverflowError):
                        partial = True
                        continue
                    if not event:
                        continue
                    event["status"] = row["status"]
                    if choice.titles and row.get("visibility", "default") in ("default", "public"):
                        title = row.get("summary")
                        event["title"] = title[:160] if isinstance(title, str) and title else "Untitled event"
                        if eid := _event_id(row.get("htmlLink")):
                            citation = f"{day} C{slot}.{len(events) + 1}"
                            event["citation"] = citation
                            sources.append(Source(citation=citation, eid=eid).model_dump())
                    events.append(event)
                if not data.get("nextPageToken"):
                    break
                if len(events) == MAX_EVENTS:
                    partial = True
                    break
                params["pageToken"] = data["nextPageToken"]
            else:
                partial = True
            results.append(dict(calendar=f"C{slot}", date=day.isoformat(), zone=calendar.zone.key,
                                events=events, partial=partial))
        self.resolve(choice.keys)
        return dict(calendars=results, calendar_sources=sources,
                    next_day=request.day + 1 if request.day + 1 < choice.days else None)
