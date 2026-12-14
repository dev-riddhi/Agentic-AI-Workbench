"""Grant snapshots cap a run. Fresh database and host checks can only narrow it."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import network
from app.connectors import calendar, consent, drive, github, gmail, local_notes as notes, notion, uploads
from app.connectors import work_sources as work
from app.connectors.accounts import ACCOUNTS
from app.features.settings.model import get_is_testing
from database.models import Agent, AgentGrant, Connection

BRIEFING = frozenset({calendar.PROVIDER, github.PROVIDER})

TOOLS = {
    **{action: (("Read a selected text passage. Begin at offset 0 and use the returned version with next_offset.", work.Page)
                if provider in work.DOCUMENTS else
                ("Read up to ten recent items from the approved source in the last seven days. No arguments.", work.Digest))
       for provider, action in work.ACTION.items()},
    "documents_search": ("Search selected uploads. Use literal for phrases, ranked for keywords, semantic for related concepts if installed. Cite exact references and follow next_offset.", uploads.Search),
    "github_digest": ("List recent issue and pull request updates. Start at slot 1 and follow next_slot.", github.Digest),
    "github_read": ("Read a description using the exact slot, number and updated timestamp from github_digest.", github.Read),
    "calendar_agenda": ("List one local day of selected events. Start at day 0 and follow next_day.", calendar.Agenda),
    "notion_search": ("Find selected Notion pages by title or permitted text. Check next_page.", notion.Search),
    "notion_read": ("Read selected Notion text using the page_id, edited and line from search.", notion.Read),
    "drive_search": ("Find selected Drive files by title and, with read permission, by text. Check next_page.", drive.Search),
    "drive_read": ("Read selected Drive text with the exact file_id, version and line from search.", drive.Read),
    "gmail_search": ("List recent thread subjects and senders in the granted label.", gmail.Search),
    "gmail_get_thread": ("Read recent plain text messages from the selected thread.", gmail.Read),
    "notes_search": ("Find granted notes by title. With read permission also search text.", notes.Search),
    "notes_read": ("Read untrusted plain text using the exact note_id, revision and line from search.", notes.Read),
}


@dataclass(frozen=True)
class Access:
    owner: UUID
    agent: UUID
    execution: UUID
    connection: UUID
    version: UUID
    actions: tuple[str, ...]
    provider: str
    thread: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    resource_count: int = 0

    def tools(self):
        return tool_specs(self.actions, self.thread)


def tool_specs(actions: tuple[str, ...], thread: str | None = None):
    return [
        dict(name=name, description=description + (
            f" Use thread_id {thread}." if name == "gmail_get_thread" else ""
        ), parameters=schema.model_json_schema())
        for name, (description, schema) in TOOLS.items() if name in actions
    ]


def _grants(db: Session, owner: UUID, agent: UUID):
    rows = db.execute(
        select(Connection, AgentGrant).join(AgentGrant).join(Agent)
        .where(Agent.id == agent, Agent.owner_id == owner, ~Agent.agent_tools.any())
        .execution_options(populate_existing=True)
    ).all()
    providers = {item.provider for item, _ in rows}
    if any(item.owner_id != owner for item, _ in rows) or not providers.issubset({notes.PROVIDER, uploads.PROVIDER, *ACCOUNTS}):
        return []
    if len(rows) > 1 and (len(rows) != 2 or providers != BRIEFING):
        return []
    return rows


def _current(db: Session, access: Access):
    return next((row for row in _grants(db, access.owner, access.agent)
                 if row[0].id == access.connection), None)


def hosted_grant(db: Session, owner: UUID, agent: UUID) -> bool:
    return any(item.provider in ACCOUNTS for item, _ in _grants(db, owner, agent))


def snapshot_all(db: Session, owner: UUID, agent: UUID, execution: UUID) -> tuple[Access, ...]:
    rows = _grants(db, owner, agent)
    if network.local_only() and any(item.provider in ACCOUNTS for item, _ in rows):
        return ()
    started_at = datetime.now(timezone.utc)
    snapshots = []
    for connection, grant in rows:
        access = _snapshot(owner, agent, execution, connection, grant, started_at)
        if access:
            snapshots.append(access)
        elif len(rows) == 2:
            # Keep the missing source visible in the report without exposing any tools.
            snapshots.append(Access(owner, agent, execution, connection.id, grant.version, (),
                                    connection.provider, started_at=started_at))
    return tuple(snapshots)


def snapshot(db: Session, owner: UUID, agent: UUID, execution: UUID) -> Access | None:
    sources = snapshot_all(db, owner, agent, execution)
    return sources[0] if len(sources) == 1 else None


def _snapshot(owner, agent, execution, connection, grant, started_at):
    thread = None
    try:
        if connection.provider in ACCOUNTS:
            ACCOUNTS[connection.provider].oauth.credentials(connection)
        if connection.provider == uploads.PROVIDER:
            allowed = {"documents_search"}
        elif connection.provider in work.ACTION:
            work.selection(connection.provider, grant.resources)
            allowed = {work.ACTION[connection.provider]}
        elif connection.provider == github.PROVIDER:
            github.Selection.parse(grant.resources)
            allowed = {"github_digest", "github_read"}
        elif connection.provider == calendar.PROVIDER:
            calendar.Selection.parse(grant.resources)
            allowed = {"calendar_agenda"}
        elif connection.provider == notion.PROVIDER:
            allowed = {"notion_search", "notion_read"}
        elif connection.provider == drive.PROVIDER:
            allowed = {"drive_search", "drive_read"}
        elif connection.provider == gmail.PROVIDER:
            allowed = {"gmail_search"}
            if len(grant.resources) == 2 and re.fullmatch(gmail.ID, grant.resources[1]):
                thread = grant.resources[1]
                allowed.add("gmail_get_thread")
        else:
            notes.resolve(owner, connection.alias, connection.binding)
            allowed = {"notes_search", "notes_read"}
    except (notes.Unavailable, consent.Unavailable):
        return None
    return Access(owner, agent, execution, connection.id, grant.version,
                  tuple(name for name in grant.actions if name in allowed), connection.provider,
                  thread, started_at, len(grant.resources))


def _mail(db, connection, resources, request):
    if len(resources) not in (1, 2) or not re.fullmatch(gmail.LABEL, resources[0]):
        raise consent.Unavailable("Gmail grant unavailable.")
    if isinstance(request, gmail.Search):
        return gmail.Mailbox(db, connection).search(resources[0], request)
    if isinstance(request, gmail.Read) and len(resources) == 2 and request.thread_id == resources[1]:
        return gmail.Mailbox(db, connection).thread(resources[0], request.thread_id)
    raise consent.Unavailable("Only the selected thread is readable.")


def _drive(db, connection, grant, request):
    refs = grant.resources
    if len(refs) <= drive.MAX_FILES:
        if isinstance(request, drive.Search):
            return drive.Drive(db, connection).search(refs, request, "drive_read" in grant.actions)
        if isinstance(request, drive.Read):
            for ref in refs:
                selected = drive.Selection.parse(ref)
                if selected.file_id == request.file_id:
                    return drive.Drive(db, connection).read(selected, request)
    raise consent.Unavailable("Drive file outside the current selection.")


def _notion(db, connection, grant, request):
    refs = grant.resources
    if len(refs) <= notion.MAX_PAGES:
        if isinstance(request, notion.Search):
            return notion.Workspace(db, connection).search(refs, request, "notion_read" in grant.actions)
        if isinstance(request, notion.Read):
            for ref in refs:
                selected = notion.Selection.parse(ref)
                if selected.page_id == request.page_id:
                    return notion.Workspace(db, connection).read(selected, request)
    raise consent.Unavailable("Notion page outside the current selection.")


def _recheck(db: Session, access: Access):
    # Access may have changed during a provider request.
    db.expire_all()
    current = _current(db, access)
    if ((network.local_only() and access.provider in ACCOUNTS)
            or not current or current[0].id != access.connection or current[0].provider != access.provider
            or current[1].version != access.version or get_is_testing(db)):
        raise consent.Unavailable("Connection access changed during the request.")


def dispatch(db: Session, access: Access, name: str, arguments: dict) -> dict:
    try:
        row = _current(db, access)
        if not row or get_is_testing(db) or (network.local_only() and row[0].provider in ACCOUNTS):
            raise notes.Unavailable
        connection, grant = row
        if (connection.id != access.connection or connection.provider != access.provider
                or grant.version != access.version
                or name not in TOOLS or name not in access.actions or name not in grant.actions
                or not 1 <= len(grant.resources) <= notes.MAX_GRANT):
            raise notes.Unavailable
        request = TOOLS[name][1].model_validate(arguments)
        if connection.provider != notes.PROVIDER:
            if connection.provider == uploads.PROVIDER:
                files = uploads.selected(db, access.owner, grant.resources)
                result = uploads.search(files, request)
                # Drop results if a file disappeared or changed while we searched.
                uploads.verify(db, access.owner, grant.resources)
            elif connection.provider in work.ACTION:
                key = work.selection(connection.provider, grant.resources)
                with work.valid_response():
                    reader = work.Reader(db, connection, recheck=lambda: _recheck(db, access))
                    result = reader.read(key, request, access.started_at)
            elif connection.provider == github.PROVIDER:
                selection = github.Selection.parse(grant.resources)
                result = github.Projects(db, connection).execute(
                    selection, request, access.started_at, recheck=lambda: _recheck(db, access)
                )
            elif connection.provider == calendar.PROVIDER:
                selection = calendar.Selection.parse(grant.resources)
                result = calendar.Schedule(db, connection).agenda(selection, request, access.started_at)
            elif connection.provider == notion.PROVIDER:
                result = _notion(db, connection, grant, request)
            elif connection.provider == drive.PROVIDER:
                result = _drive(db, connection, grant, request)
            else:
                result = _mail(db, connection, grant.resources, request)
            _recheck(db, access)
            return dict(success=True, **result)
        root, _ = notes.resolve(access.owner, connection.alias, connection.binding)
        files, limited = notes.scan(root, connection.id)
        selected = {key: files[key] for key in grant.resources if key in files}
        if isinstance(request, notes.Search):
            result = notes.search(selected, request, "notes_read" in access.actions)
            result["skipped"] |= limited or len(selected) < len(grant.resources)
        else:
            result = notes.read(connection.id, selected, request)
        return dict(success=True, **result)
    except consent.Unavailable as exc:
        return dict(success=False, error=str(exc))
    except ValidationError:
        return dict(success=False, error="Invalid connector parameters. Check the tool schema.")
    except notes.Unavailable:
        return dict(success=False, error="Source unavailable or access changed. Check Connections.")


def audit(output: dict, access: Access | None) -> dict:
    """Persist metadata only. Never copy model arguments or the retrieved excerpt."""
    result = {"success": output.get("success", False)}
    if access:
        result.update(connection_id=str(access.connection), execution_id=str(access.execution))
    if "document_sources" in output:
        result["document_sources"] = output["document_sources"]
        result["mode"] = output.get("mode", "literal")
        result["limited"] = bool(output.get("limited"))
        if output.get("skipped_pages"):
            result["skipped_pages"] = output["skipped_pages"]
    if "work_sources" in output:
        result["work_sources"] = output["work_sources"]
        result["limited"] = bool(output.get("limited"))
    if "github_sources" in output:
        result["github_sources"] = output["github_sources"]
    if "calendar_sources" in output:
        result["calendar_sources"] = output["calendar_sources"]
    if "source" in output:
        result["source"] = output["source"]
    if "thread_id" in output:
        result["thread_id"] = output["thread_id"]
    if "matches" in output:
        result["matches"] = [item.get("page_id") or item.get("file_id") or item.get("thread_id") or item.get("note_id") for item in output["matches"]]
    if not result["success"]:
        result["error"] = "Connector request denied or unavailable."
    return result
