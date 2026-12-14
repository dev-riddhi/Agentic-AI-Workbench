from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.features.runtime import controller
from app.features.agents.controller import run_agent_controller, stop_agent_controller
from app.features.agents.schemas import AgentRunRequest, AgentStopRequest
from app.features.agents.routes import owned_agent
from app.features.runtime.schemas import (
    ActiveAgentRuntimeItem,
    AgentRuntimeStatusResponse,
    AgentStartRequest,
    ModelRuntimeStatusResponse,
    ModelStartRequest,
    ModelTestRequest,
    RuntimeOverviewResponse,
    RuntimeStatusResponse,
)
from app.features.user.controller import get_current_user, require_admin
from database.database import get_db
from database.models.user import User

router = APIRouter(prefix="/runtime", dependencies=[Depends(get_current_user)])


@router.get("/overview", response_model=RuntimeOverviewResponse, status_code=status.HTTP_200_OK)
def get_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.get_runtime_overview(db=db, owner_id=current_user.id)


@router.get("/status", response_model=RuntimeStatusResponse, status_code=status.HTTP_200_OK)
def get_runtime_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.get_runtime_status(db=db, owner_id=current_user.id)


# -----------------------------------------------------------------------------
# Model Runtime Routes
# -----------------------------------------------------------------------------
@router.get("/models/status", response_model=ModelRuntimeStatusResponse, status_code=status.HTTP_200_OK)
def get_model_status(
    current_user: User = Depends(get_current_user),
):
    return controller.get_model_status()


@router.post("/models/start", response_model=ModelRuntimeStatusResponse, status_code=status.HTTP_200_OK)
def start_model(
    req: ModelStartRequest,
    current_user: User = Depends(require_admin),
):
    return controller.start_model(req)


@router.post("/models/stop", response_model=ModelRuntimeStatusResponse, status_code=status.HTTP_200_OK)
def stop_model(
    current_user: User = Depends(require_admin),
):
    return controller.stop_model()


@router.get("/models/logs", status_code=status.HTTP_200_OK)
def get_model_logs(
    lines: int = 100,
    current_user: User = Depends(require_admin),
):
    return controller.get_model_logs(lines=lines)


@router.post("/models/test", status_code=status.HTTP_200_OK)
def test_model(
    req: ModelTestRequest,
    current_user: User = Depends(require_admin),
):
    return controller.test_model(req)


# -----------------------------------------------------------------------------
# Agent Runtime Routes
# -----------------------------------------------------------------------------
@router.get("/agents/status", response_model=AgentRuntimeStatusResponse, status_code=status.HTTP_200_OK)
def get_agent_runtime_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.get_agent_runtime_status(db=db, owner_id=current_user.id)


@router.post("/agents/scheduler/start", response_model=AgentRuntimeStatusResponse, status_code=status.HTTP_200_OK)
@router.post("/agents/start-scheduler", response_model=AgentRuntimeStatusResponse, status_code=status.HTTP_200_OK)
def start_agent_scheduler(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return controller.start_agent_scheduler(db=db, owner_id=current_user.id)


@router.post("/agents/scheduler/stop", response_model=AgentRuntimeStatusResponse, status_code=status.HTTP_200_OK)
@router.post("/agents/stop-scheduler", response_model=AgentRuntimeStatusResponse, status_code=status.HTTP_200_OK)
def stop_agent_scheduler(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return controller.stop_agent_scheduler(db=db, owner_id=current_user.id)


@router.get("/agents", response_model=list[ActiveAgentRuntimeItem], status_code=status.HTTP_200_OK)
def get_active_agents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return controller.get_active_agents(db=db, owner_id=current_user.id)


@router.post("/agents/{id}/start", status_code=status.HTTP_200_OK)
def start_agent(
    req: AgentStartRequest | None = None,
    agent_id: UUID = Depends(owned_agent),
    db: Session = Depends(get_db),
):
    result = run_agent_controller(db, agent_id, AgentRunRequest(prompt=req.prompt if req else None))
    return {
        "success": result.status == "completed", "message": result.error or result.response,
        "execution_id": result.execution_id, "status": result.status, "response": result.response,
        "error": result.error, "run_context": result.run_context,
    }


@router.post("/agents/{id}/stop", status_code=status.HTTP_200_OK)
def stop_agent(
    req: AgentStopRequest | None = None,
    agent_id: UUID = Depends(owned_agent),
    db: Session = Depends(get_db),
):
    result = stop_agent_controller(db, agent_id, req)
    return {"success": True, "message": result.message}
