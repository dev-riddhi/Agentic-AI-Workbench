"""Grant snapshots cap a run. Fresh database and host checks can only narrow it."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import local_notes as notes
from app.features.settings.model import get_is_testing
from database.models import Agent, AgentGrant, Connection

TOOLS = {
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

    def tools(self):
        return [
            dict(name=name, description=description, parameters=schema.model_json_schema())
            for name, (description, schema) in TOOLS.items() if name in self.actions
        ]


def _current(db: Session, owner: UUID, agent: UUID):
    return db.execute(
        select(Connection, AgentGrant).join(AgentGrant).join(Agent)
        .where(Agent.id == agent, Agent.owner_id == owner, ~Agent.agent_tools.any(),
               Connection.owner_id == owner, Connection.provider == notes.PROVIDER)
    ).first()


def snapshot(db: Session, owner: UUID, agent: UUID, execution: UUID) -> Access | None:
    row = _current(db, owner, agent)
    if not row:
        return None
    connection, grant = row
    try:
        notes.resolve(owner, connection.alias, connection.binding)
    except notes.Unavailable:
        return None
    return Access(owner, agent, execution, connection.id, grant.version, tuple(grant.actions))


def dispatch(db: Session, access: Access, name: str, arguments: dict) -> dict:
    try:
        row = _current(db, access.owner, access.agent)
        if not row or get_is_testing(db):
            raise notes.Unavailable
        connection, grant = row
        if (connection.id != access.connection or grant.version != access.version
                or name not in TOOLS or name not in access.actions or name not in grant.actions
                or not 1 <= len(grant.resources) <= notes.MAX_GRANT):
            raise notes.Unavailable
        request = TOOLS[name][1].model_validate(arguments)
        root, _ = notes.resolve(access.owner, connection.alias, connection.binding)
        files, limited = notes.scan(root, connection.id)
        selected = {key: files[key] for key in grant.resources if key in files}
        if isinstance(request, notes.Search):
            result = notes.search(selected, request, "notes_read" in access.actions)
            result["skipped"] |= limited or len(selected) < len(grant.resources)
        else:
            result = notes.read(connection.id, selected, request)
        return dict(success=True, **result)
    except ValidationError:
        return dict(success=False, error="Invalid notes parameters. Use the exact search result.")
    except notes.Unavailable:
        return dict(success=False, error="Source unavailable or access changed. Check Connections.")


def audit(output: dict, access: Access | None) -> dict:
    """Persist metadata only. Never copy model arguments or the retrieved excerpt."""
    result = {"success": output.get("success", False)}
    if access:
        result.update(connection_id=str(access.connection), execution_id=str(access.execution))
    if "source" in output:
        result["source"] = output["source"]
    if "matches" in output:
        result["matches"] = [item["note_id"] for item in output["matches"]]
    if not result["success"]:
        result["error"] = "Notes request denied or unavailable."
    return result
