"""Read one owner-selected source. Models supply neither resource IDs nor URLs."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from time import monotonic
from typing import Literal
from urllib.parse import parse_qs, quote, unquote, urlsplit
from uuid import UUID

from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.connectors import consent, work_oauth as oauth
from app.connectors.consent import Missing, Unavailable

DOCUMENTS = {"onedrive", "onenote"}
ACTION = {key: key + "_read" for key in oauth.LABELS}
ID = r"[a-zA-Z0-9_!-]{1,256}"
CHANNEL = r"19:[A-Za-z0-9_-]{5,160}@thread\.(?:tacv2|skype)"
REF = {
    "slack": r"C[A-Z0-9]{7,20}", "jira": r"[1-9]\d{0,17}",
    "teams": r"[0-9a-f-]{36}/" + CHANNEL, "onedrive": ID, "onenote": ID,
}
MAX_MESSAGES = 10
MAX_TEXT = 128 * 1024
CHUNK = 2400


@contextmanager
def valid_response():
    try:
        yield
    except (KeyError, AttributeError, TypeError, ValueError, IndexError, OverflowError, RecursionError):
        raise Unavailable("Check the selection and provider response. Try again later.") from None


class Digest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Page(Digest):
    offset: int = Field(ge=0, le=MAX_TEXT, default=0, multiple_of=CHUNK)
    version: str | None = Field(default=None, pattern=r"^[a-f0-9]{16}$")

    @model_validator(mode="after")
    def continuation(self):
        if self.offset and not self.version:
            raise ValueError("Supply the version for later passages")
        return self


def checked_url(url, provider, *, download=False):
    if not isinstance(url, str) or not url.isascii() or not url.isprintable() or "\\" in url or " " in url:
        raise ValueError
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if (parsed.scheme != "https" or parsed.netloc != host or len(url) > (8192 if download else 2048)
            or not re.fullmatch(r"[a-z0-9.-]+", host)):
        raise ValueError
    if download:
        if provider == "onedrive" and host.endswith((".sharepoint.com", ".files.1drv.com")):
            return url
        raise ValueError
    if any(key.lower() in {"access_token", "authkey", "tempauth", "sig", "token", "code"}
           for key in parse_qs(parsed.query, keep_blank_values=True)):
        raise ValueError
    allowed = {
        "slack": host.endswith(".slack.com") and parsed.path.startswith("/archives/"),
        "jira": host.endswith(".atlassian.net") and parsed.path.startswith("/browse/"),
        "teams": host in {"teams.microsoft.com", "teams.cloud.microsoft"} and parsed.path.startswith("/l/message/"),
        "onedrive": host.endswith(".sharepoint.com"),
        "onenote": host.endswith(".sharepoint.com") or host in {"www.onenote.com", "onenote.officeapps.live.com"},
    }
    if not allowed.get(provider) or "download.aspx" in parsed.path.lower():
        raise ValueError
    return url


class Source(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    provider: Literal["slack", "jira", "onedrive", "onenote", "teams"]
    citation: str = Field(pattern=r"^\[S[a-f0-9]{10}\]$")
    url: str = Field(max_length=2048)

    @model_validator(mode="after")
    def validate_link(self):
        checked_url(self.url, self.provider)
        return self


def selection(provider, refs):
    if (len(refs) != 1 or not isinstance(refs[0], str) or not re.fullmatch(REF[provider], refs[0])):
        raise Missing("Review the selected source.")
    return refs[0]


def string(value):
    if not isinstance(value, str) or not value.strip():
        raise Unavailable("The provider returned incomplete metadata.")
    return value.strip()


def rows(value, limit):
    if not isinstance(value, list) or len(value) > limit or not all(isinstance(row, dict) for row in value):
        raise Unavailable("The provider returned an unexpected list.")
    return value


def plain(html):
    page = BeautifulSoup(string(html), "html.parser")
    for tag in page.find_all(["head", "script", "style", "iframe", "object", "noscript"]):
        tag.decompose()
    return page.get_text(separator="\n", strip=True)


def teams_ref(link):
    parsed = urlsplit(link)
    parts = parsed.path.split("/")
    if (parsed.scheme != "https" or parsed.netloc not in ("teams.microsoft.com", "teams.cloud.microsoft")
            or len(parts) < 4 or parts[1:3] != ["l", "channel"]):
        raise Missing("Paste a Teams channel link including groupId.")
    team = UUID(parse_qs(parsed.query)["groupId"][0])
    return selection("teams", [str(team) + "/" + unquote(parts[3])])


class Reader:
    def __init__(self, db, item, recheck=lambda: None):
        self.db, self.item, self.provider = db, item, item.provider
        self.credentials = oauth.credentials(item)
        self.token = self.credentials["access"]
        self.deadline = monotonic() + 18
        self.recheck = recheck
        self.renewed = False

    def get(self, path, *, params=None, kind="json", limit=512_000):
        origin = oauth.GRAPH
        if self.provider == "slack":
            origin = oauth.SLACK
        elif self.provider == "jira":
            origin = oauth.ATLASSIAN + "/ex/jira/" + self.credentials["uid"] + "/rest/api/3"
        while True:
            self.recheck()
            try:
                return oauth.request("GET", origin + path, token=self.token, params=params,
                                     timeout=self.remaining(), kind=kind, limit=limit)
            except consent.Reauthorize:
                if self.renewed:
                    raise
                self.renewed = True
                self.token = oauth.rotate(self.db, self.item, self.token)

    def remaining(self):
        left = self.deadline - monotonic()
        if left <= 0:
            raise Unavailable("Provider read timed out.")
        return min(left, 6)

    def pages(self):
        result = self.get("/me/onenote/pages", params={"$top": 30, "$select": "id,title"})
        return dict(entries=[dict(ref=selection("onenote", [row["id"]]), title=string(row["title"])[:150])
                             for row in rows(result["value"], 30)],
                    limited=bool(result.get("@odata.nextLink")))

    def resolve(self, value, *, lookup=False):
        """Resolve friendly input once. Future reads follow the reviewed stable ID."""
        provider = self.provider
        if not lookup:
            selection(provider, [value])
        if provider == "slack":
            key = selection(provider, [value])
            channel = self.get("/conversations.info", params={"channel": key})["channel"]
            if (channel["id"] != key or channel.get("is_channel") is not True or channel.get("is_member") is not True
                    or channel.get("is_private") is not False or channel.get("is_archived") is not False
                    or channel.get("is_shared") is not False):
                raise Missing("Choose a joined, active, public Slack channel without external sharing.")
            title = "#" + string(channel["name"])
        elif provider == "jira":
            if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,39}|[1-9]\d{0,17}", value):
                raise Missing("Enter a Jira project key.")
            project = self.get("/project/" + value)
            key = selection(provider, [project["id"]])
            if value not in (key, project["key"]):
                raise Missing("Project identity changed. Review the project.")
            title = string(project["key"]) + " · " + string(project["name"])
        elif provider == "teams":
            key = teams_ref(value) if lookup else value
            team, channel = key.split("/")
            result = self.get(f"/teams/{team}/channels/{quote(channel, safe='')}")
            if result["id"] != channel or result.get("membershipType") != "standard":
                raise Missing("Choose a standard Teams channel.")
            title = string(result["displayName"])
        else:
            if provider == "onedrive":
                if lookup:
                    parts = value.split("/")
                    if (any(part in ("", ".", "..") for part in parts) or re.search(r'[:\\?#%]', value)
                            or not value.lower().endswith((".txt", ".md"))):
                        raise Missing("Enter a relative path to a .txt or .md file in My files.")
                    path = "/me/drive/root:/" + quote(value, safe="/")
                else:
                    path = "/me/drive/items/" + quote(value, safe="")
                result = self.get(path, params={"$select": "id,name,size,file,remoteItem,webUrl,eTag"})
                title = string(result["name"])
                if (not title.lower().endswith((".txt", ".md")) or not isinstance(result.get("file"), dict)
                        or result.get("remoteItem") or not 0 <= result["size"] <= MAX_TEXT):
                    raise Missing("Choose a local OneDrive text file up to 128 KiB.")
                link, revision = result["webUrl"], result["eTag"]
            else:
                key = selection(provider, [value])
                result = self.get("/me/onenote/pages/" + quote(key, safe=""))
                link = result["links"]["oneNoteWebUrl"]["href"]
                title, revision = string(result["title"]), result["lastModifiedDateTime"]
            key = selection(provider, [result["id"]])
            if (provider == "onenote" or not lookup) and key != value:
                raise Missing("Selected item changed.")
            return dict(ref=key, title=title[:150], url=checked_url(link, provider), revision=string(revision))
        return dict(ref=key, title=title[:150])

    def document(self, info, request):
        key = quote(info["ref"], safe="")
        if self.provider == "onedrive":
            url = self.get(f"/me/drive/items/{key}/content", kind="location")
            self.recheck()
            text = oauth.request("GET", checked_url(url, "onedrive", download=True), kind="text",
                                 timeout=self.remaining(), limit=MAX_TEXT)
            if "\0" in text:
                raise Missing("Only UTF-8 text is supported.")
        else:
            text = plain(self.get(f"/me/onenote/pages/{key}/content", kind="text"))
        if len(text) > MAX_TEXT:
            raise Unavailable("Page exceeds 131,072 characters.")
        version = sha256((info["revision"] + "\0" + text).encode()).hexdigest()[:16]
        if (request.version and request.version != version or request.offset > len(text)
                or self.resolve(info["ref"])["revision"] != info["revision"]):
            raise Missing("Content changed or offset is unavailable. Start a new read.")
        end = request.offset + CHUNK
        part = text[request.offset:end]
        entries = [(part, info["url"], f"{version}/{request.offset}")] if part.strip() else []
        return entries, end < len(text), dict(version=version, next_offset=end if end < len(text) else None)

    def activity(self, key, now):
        entries = []
        since = now - timedelta(days=7)
        if self.provider == "slack":
            data = self.get("/conversations.history", params={"channel": key, "limit": MAX_MESSAGES,
                                                               "oldest": str(since.timestamp()), "latest": str(now.timestamp())})
            limited = bool(data.get("has_more"))
            for row in rows(data["messages"], MAX_MESSAGES):
                stamp = string(row["ts"])
                if not re.fullmatch(r"\d{10}\.\d{6}", stamp):
                    raise ValueError
                if row.get("type") != "message" or row.get("subtype") or not row.get("text"):
                    limited = True
                    continue
                if since.timestamp() <= float(stamp) <= now.timestamp():
                    link = self.credentials["base"] + f"/archives/{key}/p" + stamp.replace(".", "")
                    entries.append((string(row["text"]), link, datetime.fromtimestamp(float(stamp), timezone.utc).isoformat()))
        elif self.provider == "jira":
            data = self.get("/search/jql", params={
                "jql": f"project = {key} AND updated >= -7d ORDER BY updated DESC",
                "fields": "project,summary,status,updated", "maxResults": MAX_MESSAGES,
            })
            limited = bool(data.get("nextPageToken") or data.get("isLast") is False)
            for issue in rows(data["issues"], MAX_MESSAGES):
                fields = issue["fields"]
                if fields["project"]["id"] != key or not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", issue["key"]):
                    raise Missing("Unexpected project in Jira response.")
                stamp = string(fields["updated"])
                if since <= datetime.fromisoformat(stamp) <= now:
                    text = f'{issue["key"]} · {string(fields["status"]["name"])} · {string(fields["summary"])}'
                    entries.append((text, self.credentials["base"] + "/browse/" + issue["key"], stamp))
        else:
            team, channel = key.split("/")
            data = self.get(f"/teams/{team}/channels/{quote(channel, safe='')}/messages", params={"$top": MAX_MESSAGES})
            limited = bool(data.get("@odata.nextLink"))
            for row in rows(data["value"], MAX_MESSAGES):
                identity = row["channelIdentity"]
                if identity["teamId"] != team or identity["channelId"] != channel:
                    raise Missing("Unexpected channel in Teams response.")
                if row.get("messageType") != "message" or row.get("deletedDateTime"):
                    limited = True
                    continue
                stamp = string(row["createdDateTime"])
                if since <= datetime.fromisoformat(stamp) <= now:
                    body = row["body"]
                    text = plain(body["content"]) if body["contentType"] == "html" else string(body["content"])
                    entries.append((text, row["webUrl"], stamp))
        return entries, limited, {}

    def read(self, key, request, now):
        info = self.resolve(key)
        if self.provider in DOCUMENTS:
            entries, limited, extra = self.document(info, request)
        else:
            entries, limited, extra = self.activity(key, now)
        hits, sources = [], []
        for text, link, stamp in entries:
            digest = sha256(f"{self.provider}/{key}/{link}/{stamp}".encode()).hexdigest()
            source = Source(provider=self.provider, url=link, citation=f"[S{digest[:10]}]")
            sources.append(source.model_dump())
            size = CHUNK if self.provider in DOCUMENTS else 600
            hits.append(dict(text=text[:size], citation=source.citation,
                             **({"timestamp": stamp} if self.provider not in DOCUMENTS else {})))
            limited |= len(text) > size
        return dict(title=info["title"], hits=hits, work_sources=sources, limited=limited, **extra)


def cited_answer(answer, calls):
    sources = set()
    partial = False
    for call in calls:
        if call["name"] in ACTION.values():
            result = call["result"]
            partial |= not result.get("success") or bool(result.get("limited"))
            sources.update(source["citation"] for source in result.get("work_sources", []))
    cited = set(re.findall(r"\[S[^\]\n]*\]", answer))
    if not cited or not cited.issubset(sources):
        return "Insufficient evidence. Check the selected source, permissions and returned references."
    if partial:
        answer += "\n\nCoverage was limited. The source may contain additional information."
    return answer
