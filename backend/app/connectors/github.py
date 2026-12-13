"""Read selected GitHub App repositories using fixed, bounded queries."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import re
from time import monotonic
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.connectors import github_oauth as oauth
from app.connectors.consent import Configuration, Missing, Unavailable
from database.models import Connection

PROVIDER = "github"
KEY = r"^[a-f0-9]{64}$"
NAME = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}/[A-Za-z0-9_.-]{1,100}$"
STAMP = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"
MAX_REPOS = 3

# Titles and review state only. Never interpolate model input into query text.
DIGEST = """
query Digest($id: ID!) {
  node(id: $id) {
    ... on Repository {
      nameWithOwner
      issues(first: 10, orderBy: {field: UPDATED_AT, direction: DESC}) {
        pageInfo { hasNextPage }
        nodes { id number title state updatedAt }
      }
      pullRequests(first: 10, orderBy: {field: UPDATED_AT, direction: DESC}) {
        pageInfo { hasNextPage }
        nodes {
          id number title state updatedAt isDraft reviewDecision
          reviewRequests(first: 1) { totalCount }
        }
      }
    }
  }
}
"""
DESCRIPTION = """
query Description($id: ID!) {
  node(id: $id) {
    __typename
    ... on Issue { number updatedAt body repository { nameWithOwner } }
    ... on PullRequest { number updatedAt body repository { nameWithOwner } }
  }
}
"""


class Digest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    slot: int = Field(default=1, ge=1, le=MAX_REPOS, description="Repository position. Start with 1.")


class Read(Digest):
    number: int = Field(ge=1, le=2_147_483_647)
    updated: str = Field(pattern=STAMP)


class Source(BaseModel):
    model_config = ConfigDict(strict=True)
    repository: str = Field(pattern=NAME)
    kind: Literal["issue", "pull"]
    number: int = Field(ge=1, le=2_147_483_647)
    updated: str = Field(pattern=STAMP)


@dataclass(frozen=True)
class Selection:
    keys: tuple[str, ...]
    days: int

    def refs(self):
        return [f"{self.days}/{key}" for key in self.keys]

    @classmethod
    def parse(cls, refs):
        if 1 <= len(refs) <= MAX_REPOS:
            days = refs[0].partition("/")[0]
            keys = tuple(ref.partition("/")[2] for ref in refs)
            if (days in {"1", "7", "30"} and len(set(keys)) == len(keys)
                    and all(re.fullmatch(KEY, key) for key in keys)):
                selection = cls(keys, int(days))
                if selection.refs() == refs:
                    return selection
        raise Missing("Review the GitHub selection.")


@dataclass(frozen=True)
class Repository:
    name: str
    node: str
    private: bool


class Projects:
    def __init__(self, db: Session, item: Connection):
        self.db, self.item, self.connection = db, item, item.id
        self.deadline = monotonic() + 18
        self.token = oauth.credentials(item)["access"]
        self.renewed = False

    def _request(self, method, path, **kwargs):
        if monotonic() >= self.deadline:
            raise Unavailable("GitHub request timed out. Try fewer repositories.")
        try:
            return oauth.request(method, path, token=self.token, **kwargs)
        except oauth.Unauthorized:
            if self.renewed:
                raise
            self.renewed = True
            self.token = oauth.rotate(self.db, self.item, self.token)
            return self._request(method, path, **kwargs)

    def _list(self, path, field, limit):
        data = self._request("GET", path, params={"per_page": limit})
        rows, count = data.get(field), data.get("total_count")
        if not isinstance(rows, list) or type(count) is not int or not all(isinstance(r, dict) for r in rows):
            raise Unavailable("Unexpected GitHub inventory.")
        return rows[:limit], count > limit

    def repositories(self):
        installs, limited = self._list("/user/installations", "installations", 5)
        found = {}
        for install in installs:
            installation = install.get("id")
            if type(installation) is not int or installation <= 0 or install.get("suspended_at"):
                continue
            permissions = install.get("permissions")
            if (not isinstance(permissions, dict) or permissions.get("issues") != "read"
                    or permissions.get("pull_requests") != "read"
                    or set(permissions) - {"issues", "pull_requests", "metadata"}
                    or any(level != "read" for level in permissions.values())):
                raise Configuration("Enable only read access to Issues, Pull requests and Metadata in the GitHub App.")
            rows, more = self._list(f"/user/installations/{installation}/repositories", "repositories", 100)
            limited |= more
            for row in rows:
                name, key, node = row.get("full_name"), row.get("id"), row.get("node_id")
                if (not isinstance(name, str) or not re.fullmatch(NAME, name) or name.split("/")[1] in {".", ".."}
                        or type(key) is not int or key <= 0 or row.get("disabled")
                        or not isinstance(node, str) or not 1 <= len(node) <= 256):
                    continue
                digest = sha256(f"{self.connection}/{installation}/{key}/{name}".encode()).hexdigest()
                found[digest] = Repository(name, node, row.get("private") is not False)
        return found, limited

    def resolve(self, keys):
        found, limited = self.repositories()
        if any(key not in found for key in keys):
            if limited:
                raise Unavailable("GitHub inventory incomplete. Review the app installation.")
            raise Missing("Repository unavailable or renamed. Review GitHub access.")
        return [found[key] for key in keys]

    def _query(self, query, node):
        result = self._request("POST", "/graphql", json=dict(query=query, variables={"id": node}))
        data = result.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("node"), dict):
            raise Missing("GitHub item unavailable. Refresh the selection.")
        return data["node"]

    def _recent(self, repo, since, until):
        data = self._query(DIGEST, repo.node)
        if data.get("nameWithOwner") != repo.name:
            raise Missing("Repository changed. Check access.")
        entries, partial = [], False
        for group, kind in (("issues", "issue"), ("pullRequests", "pull")):
            connection = data[group]
            rows = connection["nodes"]
            last = None
            for row in rows[:10]:
                updated = datetime.fromisoformat(row["updatedAt"])
                last = updated
                if not since <= updated <= until:
                    continue
                source = Source(repository=repo.name, number=row["number"], kind=kind, updated=row["updatedAt"])
                item = dict(number=source.number, kind=kind, updated=source.updated, title=row["title"][:180],
                            state=row["state"])
                if kind == "pull":
                    reviews = row.get("reviewRequests") or {}
                    item.update(draft=row["isDraft"], decision=row.get("reviewDecision"),
                                requested_reviews=reviews.get("totalCount") if row["state"] == "OPEN" else 0)
                entries.append((row["id"], source, item))
            if connection["pageInfo"]["hasNextPage"] and (last is None or last >= since):
                partial = True
        return entries, partial

    def execute(self, selection: Selection, request: Digest, now: datetime, *, recheck: Callable[[], None]):
        if request.slot > len(selection.keys):
            raise Missing("Repository outside the selection.")
        key = selection.keys[request.slot - 1]
        repo, = self.resolve([key])
        recheck()
        since = now - timedelta(days=selection.days)
        try:
            entries, partial = self._recent(repo, since, now)
            if isinstance(request, Read):
                selected = next(((node, source) for node, source, _ in entries
                                 if source.number == request.number and source.updated == request.updated), None)
                if not selected:
                    raise Missing("Item changed or outside the digest. Refresh the digest.")
                node, source = selected
                recheck()
                row = self._query(DESCRIPTION, node)
                expected = "Issue" if source.kind == "issue" else "PullRequest"
                if (row["__typename"] != expected or row["repository"]["nameWithOwner"] != repo.name
                        or row["number"] != source.number or row["updatedAt"] != source.updated):
                    raise Missing("GitHub item changed. Refresh the digest.")
                if not isinstance(row["body"], str):
                    raise Unavailable("GitHub description unavailable.")
                result = dict(repository=repo.name, number=source.number, kind=source.kind,
                              description=row["body"][:2400], truncated=len(row["body"]) > 2400,
                              github_sources=[source.model_dump()])
            else:
                result = dict(repository=repo.name, since=since.isoformat(), partial=partial,
                              items=[item for _, _, item in entries],
                              next_slot=request.slot + 1 if request.slot < len(selection.keys) else None,
                              github_sources=[source.model_dump() for _, source, _ in entries])
        except (KeyError, AttributeError, TypeError, ValueError):
            raise Unavailable("Unexpected GitHub response. Try again later.") from None
        if self.resolve([key]) != [repo]:
            raise Missing("Repository access changed. Check access.")
        return result
