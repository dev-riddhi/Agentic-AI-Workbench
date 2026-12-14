import mimetypes
from typing import Sequence
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.features.agent_outputs import model
from app.features.agent_outputs.schemas import AgentOutputPreviewResponse
from app.features.agent_outputs.storage import stored_file
from database.models.agent_output import AgentOutput


def list_outputs_controller(
    db: Session,
    owner_id: UUID,
    skip: int = 0,
    limit: int = 100,
    agent_id: UUID | None = None,
    output_type: str | None = None,
    search: str | None = None,
) -> Sequence[AgentOutput]:
    return model.get_agent_outputs(
        db=db,
        owner_id=owner_id,
        skip=skip,
        limit=limit,
        agent_id=agent_id,
        output_type=output_type,
        search=search,
    )


def get_output_by_id_controller(db: Session, output_id: UUID) -> AgentOutput:
    output = model.get_agent_output_by_id(db=db, output_id=output_id)
    if not output:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent output with ID '{output_id}' was not found.",
        )
    return output


def download_output_controller(db: Session, output_id: UUID) -> Response:
    output = get_output_by_id_controller(db=db, output_id=output_id)

    actual_file = stored_file(db, output)
    headers = {"Access-Control-Expose-Headers": "Content-Disposition", "Cache-Control": "private, no-store"}
    if actual_file:
        return FileResponse(
            path=str(actual_file), filename=actual_file.name, headers=headers,
            media_type=output.mime_type or mimetypes.guess_type(str(actual_file))[0] or "application/octet-stream",
        )
    # A stored excerpt is never a replacement for a missing file.
    if not output.file_path and output.content_preview:
        return Response(
            content=output.content_preview, media_type="text/plain",
            headers={**headers, "Content-Disposition": 'attachment; filename="output.txt"'},
        )
    raise HTTPException(status_code=404, detail="Output file unavailable.")


def preview_output_controller(db: Session, output_id: UUID) -> AgentOutputPreviewResponse:
    output = get_output_by_id_controller(db=db, output_id=output_id)
    actual_file = stored_file(db, output)

    text_extensions = {".txt", ".md", ".json", ".csv", ".tsv", ".xml", ".html", ".py", ".yaml", ".yml", ".sql"}
    is_text = False
    content_text: str | None = None

    if actual_file:
        ext = actual_file.suffix.lower()
        if ext in text_extensions or (output.mime_type and "text" in output.mime_type):
            is_text = True
            try:
                with open(actual_file, "r", encoding="utf-8", errors="replace") as f:
                    content_text = f.read(100000)  # Read up to ~100KB for preview
            except Exception:
                content_text = output.content_preview
        else:
            is_text = False
            content_text = output.content_preview
    else:
        content_text = output.content_preview
        is_text = True

    return AgentOutputPreviewResponse(
        id=output.id,
        title=output.title,
        output_type=output.output_type,
        file_path=output.file_path,
        file_size=output.file_size,
        mime_type=output.mime_type,
        content=content_text,
        is_binary=not is_text,
    )


def delete_output_controller(db: Session, output_id: UUID) -> None:
    output = get_output_by_id_controller(db=db, output_id=output_id)

    actual_file = stored_file(db, output, deleting=True)
    if actual_file:
        try:
            actual_file.unlink()
        except OSError as exc:
            raise HTTPException(status_code=409, detail="Could not remove the file. Try again.") from exc

    model.delete_agent_output(db=db, output=output)
