from datetime import datetime, timezone
from threading import Event
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.features.agents import activity, controller
from app.features.agents.stream import AgentStreamResponse
from app.features.agents.dashboard import Dashboard, RunDetail, dashboard, run_detail
from app.features.agents.schemas import (
    AgentCreate,
    AgentResponse,
    AgentRunRequest,
    AgentRunResponse,
    AgentStopRequest,
    AgentStopResponse,
    AgentUpdate,
    AvailableToolResponse,
    DocumentResponse,
    AgentActionResponse,
)
from app.features.user.controller import get_current_user
from database.database import get_db
from app.runtime.recovery import PENDING
from database.models import Agent, AgentAction, User

router = APIRouter(prefix="/agents", dependencies=[Depends(get_current_user)])


def owned_agent(
    id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user),
) -> UUID:
    if not db.query(Agent.id).filter_by(id=id, owner_id=user.id).first():
        raise HTTPException(status_code=404, detail="Agent not found")
    return id


@router.get("", response_model=list[AgentResponse], status_code=status.HTTP_200_OK)
@router.get("/", response_model=list[AgentResponse], status_code=status.HTTP_200_OK)
def get_agents(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.get_agents_controller(
        db=db,
        owner_id=current_user.id,
        skip=skip,
        limit=limit,
    )


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(
    agent_in: AgentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.create_agent_controller(
        db=db,
        owner_id=current_user.id,
        agent_in=agent_in,
    )


@router.get("/running", response_model=list[AgentResponse], status_code=status.HTTP_200_OK)
def get_running_agents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.get_running_agents_controller(db=db, owner_id=current_user.id)


@router.get("/tools", response_model=list[AvailableToolResponse], status_code=status.HTTP_200_OK)
def get_available_tools(
    current_user: User = Depends(get_current_user),
):
    return controller.get_available_tools_controller()


@router.get("/actions/latest", response_model=list[AgentActionResponse], status_code=status.HTTP_200_OK)
def get_latest_agent_actions(
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieves the latest executed agent actions and final output records for the signed-in operator."""
    return controller.get_latest_agent_actions_controller(db=db, limit=limit, owner_id=current_user.id)


@router.get("/dashboard", response_model=Dashboard)
def get_dashboard(
    search: str = Query("", max_length=100),
    group: str = Query("all", pattern="^(all|running|scheduled|manual)$"),
    skip: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return dashboard(db, user.id, search, group, skip, limit)


@router.get("/history", response_model=activity.History)
def history(
    agent_id: UUID | None = None,
    outcome: str = Query("all", pattern="^(all|completed|cancelled|issues|review|failed|timed_out|interrupted|output_failed|tool_limit)$"),
    days: int = Query(0, ge=0, le=365),
    search: str = Query("", max_length=100),
    skip: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return activity.history(db, user.id, agent_id, outcome, days, search, skip, limit)


@router.post("/schedule-preview", response_model=activity.Preview)
def schedule_preview(body: activity.PreviewRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return activity.preview(db, user.id, body, datetime.now(timezone.utc).replace(tzinfo=None))


@router.get("/{id}/actions/{action_id}", response_model=RunDetail)
def get_run(action_id: UUID, id: UUID = Depends(owned_agent), db: Session = Depends(get_db)):
    return run_detail(db, id, action_id)


class Review(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    acknowledge: bool


@router.post("/{id}/actions/{action_id}/review", response_model=RunDetail)
def review_interruption(action_id: UUID, body: Review, id: UUID = Depends(owned_agent),
                        db: Session = Depends(get_db)):
    """Release only this hold. The original schedule claim remains consumed."""
    if not body.acknowledge:
        raise HTTPException(422, "Confirm that you checked the interrupted run.")
    result = db.execute(update(AgentAction).where(
        AgentAction.id == action_id, AgentAction.agent_id == id, *PENDING,
    ).values(reviewed_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        raise HTTPException(409, "No pending review for this run. Refresh the page.")
    db.commit()
    return run_detail(db, id, action_id)


@router.get("/{id}", response_model=AgentResponse, status_code=status.HTTP_200_OK)
def get_agent(
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    return controller.get_agent_controller(db=db, agent_id=id)


@router.put("/{id}", response_model=AgentResponse, status_code=status.HTTP_200_OK)
@router.patch("/{id}", response_model=AgentResponse, status_code=status.HTTP_200_OK)
def update_agent(
    agent_in: AgentUpdate,
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    return controller.update_agent_controller(
        db=db,
        agent_id=id,
        agent_in=agent_in,
    )


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    controller.delete_agent_controller(db=db, agent_id=id)


@router.post("/{id}/run", response_model=AgentRunResponse, status_code=status.HTTP_200_OK)
def run_agent(
    run_in: AgentRunRequest,
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    return controller.run_agent_controller(
        db=db,
        agent_id=id,
        run_in=run_in,
    )


@router.post("/{id}/run/stream")
def run_agent_stream(
    run_in: AgentRunRequest,
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    """Executes the agent and streams lifecycle events and keep-alive heartbeats in real-time via SSE."""
    cancel = Event()
    return AgentStreamResponse(
        controller.run_agent_stream_controller(db, id, run_in, cancel), cancel,
    )


class ExecutionStatus(BaseModel):
    execution_id: UUID
    status: str
    action_id: UUID | None = None


@router.get("/{id}/executions/{execution_id}", response_model=ExecutionStatus)
def execution_status(
    execution_id: UUID, response: Response, id: UUID = Depends(owned_agent), db: Session = Depends(get_db),
):
    """Resolve one run after disconnect without returning prompts or starting work."""
    response.headers["Cache-Control"] = "no-store"
    active = controller.get_agent_thread_status_controller(id)
    if active.get("execution_id") == str(execution_id):
        return ExecutionStatus(execution_id=execution_id, status=active["status"])
    saved = db.execute(select(AgentAction.id, AgentAction.status).where(
        AgentAction.agent_id == id, AgentAction.execution_id == str(execution_id)
    )).one_or_none()
    if not saved:
        raise HTTPException(404, "No confirmed outcome for this execution")
    return ExecutionStatus(execution_id=execution_id, status=saved.status, action_id=saved.id)


@router.post("/{id}/stop", response_model=AgentStopResponse, status_code=status.HTTP_200_OK)
def stop_agent(
    stop_in: AgentStopRequest | None = None,
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    return controller.stop_agent_controller(
        db=db,
        agent_id=id,
        stop_in=stop_in,
    )


@router.get("/{id}/documents", response_model=list[DocumentResponse], status_code=status.HTTP_200_OK)
def get_agent_documents(
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    return controller.get_agent_documents_controller(db=db, agent_id=id)


@router.get("/{id}/thread-status", status_code=status.HTTP_200_OK)
def get_agent_thread_status(
    id: UUID = Depends(owned_agent),
):
    """Retrieves the live RuntimeThread status for the agent."""
    return controller.get_agent_thread_status_controller(agent_id=id)


@router.get("/{id}/actions", response_model=list[AgentActionResponse], status_code=status.HTTP_200_OK)
def get_agent_actions(
    action_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    id: UUID = Depends(owned_agent),
):
    """Retrieves executed agent actions and final output records for a specific agent."""
    return controller.get_agent_actions_controller(db=db, agent_id=id, limit=limit, action_id=action_id)


