"""Match a saved file to its account and execution independently of tool context."""
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.tools.file.file_security import output_path_in, output_root
from database.models import Agent, AgentOutput


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


def stored_file(db: Session, output: AgentOutput, *, deleting: bool = False) -> Path | None:
    """Return None for absent files or when deleting only a shared reference."""
    if not output.file_path:
        return None
    unavailable = HTTPException(status_code=404, detail="Output file unavailable.")
    try:
        root = output_root()
        path = output_path_in(root, output.file_path)
        parts = path.relative_to(root).parts
        if not parts:
            raise unavailable
        owner = output.agent.owner_id if output.agent else None
        directory_owner = _uuid(parts[0]) if len(parts) > 1 else None
        if directory_owner is not None and directory_owner != owner:
            raise unavailable

        # Pre-isolation rows can also have execution IDs. Only the reserved
        # account/runs/UUID/ layout identifies an isolated file.
        isolated = (directory_owner is not None and len(parts) >= 4
                    and parts[1].lower() == "runs" and _uuid(parts[2]) is not None)
        if isolated:
            if str(_uuid(parts[2])) != output.execution_id:
                raise unavailable
            if output.action_id and (
                not output.action or output.action.agent_id != output.agent_id
                or output.action.execution_id != output.execution_id
            ):
                raise unavailable
        if not path.is_file():
            return None

        # Legacy paths can be relative or absolute, with either separator.
        # Unscoped files with conflicting owners require manual reconciliation.
        if deleting or directory_owner is None:
            query = select(AgentOutput.file_path, Agent.owner_id).outerjoin(Agent).where(
                AgentOutput.id != output.id, AgentOutput.file_path.is_not(None),
            )
            if isolated:
                query = query.where(AgentOutput.execution_id == output.execution_id)
            shared = False
            for other, other_owner in db.execute(query).yield_per(128):
                if Path(other.strip().replace("\\", "/")).name.casefold() != path.name.casefold():
                    continue
                try:
                    if output_path_in(root, other) != path:
                        continue
                except (OSError, ValueError, RuntimeError):
                    continue
                if other_owner != owner:
                    raise unavailable
                shared = True
            if deleting and shared:
                return None
        return path
    except (OSError, ValueError, RuntimeError) as exc:
        raise unavailable from exc
