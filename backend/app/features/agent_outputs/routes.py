from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.features.agent_outputs import controller
from app.features.agent_outputs.schemas import AgentOutputPreviewResponse, AgentOutputResponse
from app.features.agent_outputs.pages import Category, OutputPage, output_page
from app.features.user.controller import get_current_user
from database.database import get_db
from database.models import Agent, AgentOutput, User

router = APIRouter(prefix="/outputs")


def owned_output(
    id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user),
) -> UUID:
    row = db.query(AgentOutput.id).join(Agent).filter(
        AgentOutput.id == id, Agent.owner_id == user.id,
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Output not found")
    return id


@router.get("/", response_model=list[AgentOutputResponse], status_code=status.HTTP_200_OK)
def list_outputs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    agent_id: UUID | None = Query(default=None),
    output_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.list_outputs_controller(
        db=db,
        skip=skip,
        limit=limit,
        agent_id=agent_id,
        output_type=output_type,
        search=search,
        owner_id=current_user.id,
    )


@router.get("/page")
def list_page(
    agent_id: UUID | None = None,
    category: Category = "all",
    search: str = Query("", max_length=200),
    skip: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OutputPage:
    return output_page(db, current_user.id, agent_id, search, category, skip, limit)


@router.get("/{id}", response_model=AgentOutputResponse, status_code=status.HTTP_200_OK)
def get_output(
    id: UUID = Depends(owned_output),
    db: Session = Depends(get_db),
):
    return controller.get_output_by_id_controller(db=db, output_id=id)


@router.get("/{id}/download")
def download_output(
    id: UUID = Depends(owned_output),
    db: Session = Depends(get_db),
) -> Response:
    return controller.download_output_controller(db=db, output_id=id)


@router.get("/{id}/preview", response_model=AgentOutputPreviewResponse, status_code=status.HTTP_200_OK)
def preview_output(
    id: UUID = Depends(owned_output),
    db: Session = Depends(get_db),
):
    return controller.preview_output_controller(db=db, output_id=id)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_output(
    id: UUID = Depends(owned_output),
    db: Session = Depends(get_db),
):
    controller.delete_output_controller(db=db, output_id=id)
