"""Execution facts and output registration for one terminal run."""
from hashlib import sha256
import logging
import mimetypes
from pathlib import Path
import re
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.features.automation.drafts import scheduled_draft
from app.datetime_utils import UTCDateTime
from app.runtime.schedule_dispatch import Occurrence
from database.models import AgentAction, AgentOutput, AgentTrigger, Runtime

logger = logging.getLogger(__name__)
SAVE_ERRORS = {
    "output_failed": "Run history saved. At least one output could not be saved or linked. Check files before retrying.",
    "history_failed": "Could not confirm that run history was saved. Copy the response and check files before retrying.",
}


class RunContext(BaseModel):
    provider: Literal["llama.cpp", "gemini", "custom"]
    requested_model: str | None
    models: list[str] = Field(default_factory=list)
    trigger: AgentTrigger
    scheduled_for: UTCDateTime | None
    instruction_revision: str
    execution_status: str | None = None

    @classmethod
    def capture(cls, provider: str, requested: str | None, instructions: str, occurrence: Occurrence | None):
        return cls(
            provider=provider, requested_model=requested,
            trigger=occurrence.trigger if occurrence else AgentTrigger.MANUAL,
            scheduled_for=occurrence.due if occurrence else None,
            instruction_revision=sha256(instructions.encode("utf-8")).hexdigest(),
        )

    def responded(self, model: str) -> None:
        """Record model changes in response order, including a return to the first model."""
        if not self.models or self.models[-1] != model:
            self.models.append(model)


def _deliverable(action: AgentAction, target: str) -> dict:
    from app.tools.file.create_file import create_file

    slug = re.sub(r"[^\w\-]", "_", action.agent_name.lower())[:30]
    result = create_file(
        file_path=f"{slug}_{action.execution_id}.{target}", file_type=target,
        content=action.final_output, title=f"{action.agent_name} Deliverable", overwrite=False,
    )
    if not isinstance(result, dict) or not result.get("success") or not result.get("file_path"):
        raise OSError("Output writer did not confirm creation")
    return result


def stage_output(pending: dict, name: str, result: dict) -> bool:
    """Track successful writes and moves in call order, including reused filenames."""
    if name in {"create_file", "write_create_file", "edit_file", "create_pdf_from_markdown"}:
        path = result.get("file_path") or result.get("output_path")
        if not result.get("success") or not isinstance(path, str) or not path:
            return False
        # Some writers return a path without staging metadata.
        pending.setdefault(path, {})
    elif name == "delete_rename_file" and result.get("success"):
        source = Path(result["source_path"])
        for path in list(pending):
            file = Path(path)
            if file.is_relative_to(source):
                metadata = pending.pop(path)
                if result["action"] == "rename":
                    moved = Path(result["target_path"]) / file.relative_to(source)
                    if file == source:
                        metadata.update(title=moved.name, output_type=moved.suffix.lstrip(".").lower())
                    pending[str(moved)] = metadata
    return True


def prepare_outputs(action: AgentAction, pending: dict, failed: bool, target: str) -> tuple[list[AgentOutput], bool]:
    """Recheck staged paths against the execution directory before saving history."""
    from app.tools.file.file_security import resolve_output_path

    if not pending and action.status == "completed" and action.final_output.strip():
        result = _deliverable(action, target)
        pending.setdefault(result["file_path"], {"content_preview": action.final_output[:500]})

    records = {}
    for path, metadata in pending.items():
        try:
            file = resolve_output_path(path)
            if not file.is_file():
                raise OSError("Missing output")
            if file not in records:
                records[file] = AgentOutput(
                    id=uuid4(), agent_id=action.agent_id, agent_name=action.agent_name,
                    execution_id=action.execution_id, action_id=action.id,
                    title=metadata.get("title") or file.name,
                    output_type=metadata.get("output_type") or file.suffix.lstrip(".").lower() or "file",
                    file_path=str(file), file_size=file.stat().st_size,
                    mime_type=mimetypes.guess_type(str(file))[0],
                    content_preview=metadata.get("content_preview"),
                )
        except (OSError, ValueError, RuntimeError):
            failed = True
    return list(records.values()), failed


def save_run(db: Session, action: AgentAction, pending: dict, failed: bool, target: str) -> tuple[str, list[dict]]:
    """Publish output IDs only after commit. Keep the answer if an output insert fails."""
    try:
        outputs, failed = prepare_outputs(action, pending, failed, target)
    except Exception:
        outputs, failed = [], True
    db.add(action)
    db.flush()
    if outputs:
        try:
            with db.begin_nested():
                db.add_all(outputs)
                db.flush()
        except Exception:
            outputs, failed = [], True
    if failed:
        logger.warning("Output persistence failed for execution %s", action.execution_id)
        action.status = "output_failed"
    try:
        with db.begin_nested():
            scheduled_draft(db, action)
    except Exception:
        logger.warning("Could not prepare a scheduled draft for execution %s", action.execution_id)
    status = action.status
    saved = [
        dict(id=str(output.id), title=output.title, output_type=output.output_type,
             file_path=output.file_path, file_size=output.file_size)
        for output in outputs
    ]
    # A crash leaves either the running marker or the committed result.
    db.execute(delete(Runtime).where(
        Runtime.id == UUID(action.execution_id), Runtime.agent_id == action.agent_id,
    ))
    db.commit()
    return status, saved
