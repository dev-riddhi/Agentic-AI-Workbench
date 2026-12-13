from collections.abc import Generator
from datetime import datetime, timezone
import json
import logging
import queue
import threading
import time
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.features.agents import model
from app.features.ai_model import model as ai_model_model
from app.features.agents.schemas import (
    AgentCreate,
    AgentRunRequest,
    AgentRunResponse,
    AgentStopRequest,
    AgentStopResponse,
    AgentUpdate,
)
from app.runtime.agent_runtime import agent_runtime
from database.models import Agent, Document

logger = logging.getLogger(__name__)

def get_agents_controller(
    db: Session,
    owner_id: UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Agent]:
    return model.get_agents(db=db, owner_id=owner_id, skip=skip, limit=limit)


def get_agent_controller(db: Session, agent_id: UUID) -> Agent:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )
    return agent


def get_agent_thread_status_controller(agent_id: UUID) -> dict[str, Any]:
    """Inspects the active or latest RuntimeThread for an agent."""
    return agent_runtime.get_agent_thread_status(agent_id)


def create_agent_controller(
    db: Session,
    owner_id: UUID,
    agent_in: AgentCreate,
) -> Agent:
    ai_model = ai_model_model.get_ai_model_by_id(db=db, model_id=agent_in.model_id)
    if not ai_model:
        raise HTTPException(status_code=404, detail="Model not found")

    tools = model.resolve_tools(db=db, identifiers=agent_in.tools)
    documents = model.resolve_documents(db=db, doc_ids=agent_in.document_ids, owner_id=owner_id)

    return model.create_agent(
        db=db,
        owner_id=owner_id,
        name=agent_in.name,
        description=agent_in.description,
        instructions=agent_in.instructions,
        model_id=ai_model.id,
        model_name=ai_model.name,
        trigger=agent_in.trigger,
        schedule=agent_in.schedule,
        max_execution_time=agent_in.max_execution_time,
        max_tool_calls=agent_in.max_tool_calls,
        concurrency=agent_in.concurrency,
        retries=agent_in.retries,
        tools=tools,
        documents=documents,
    )


def update_agent_controller(
    db: Session,
    agent_id: UUID,
    agent_in: AgentUpdate,
) -> Agent:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    model_name = None
    target_model_id = agent_in.model_id
    if target_model_id is not None:
        ai_model = ai_model_model.get_ai_model_by_id(db=db, model_id=target_model_id)
        if not ai_model:
            raise HTTPException(status_code=404, detail="Model not found")
        model_name = ai_model.name

    tools = (
        model.resolve_tools(db=db, identifiers=agent_in.tools)
        if agent_in.tools is not None
        else None
    )
    documents = (
        model.resolve_documents(db=db, doc_ids=agent_in.document_ids, owner_id=agent.owner_id)
        if agent_in.document_ids is not None
        else None
    )

    return model.update_agent(
        db=db,
        agent=agent,
        name=agent_in.name,
        description=agent_in.description,
        instructions=agent_in.instructions,
        model_id=target_model_id,
        model_name=model_name,
        trigger=agent_in.trigger,
        schedule=agent_in.schedule,
        max_execution_time=agent_in.max_execution_time,
        max_tool_calls=agent_in.max_tool_calls,
        concurrency=agent_in.concurrency,
        retries=agent_in.retries,
        tools=tools,
        documents=documents,
        fields_set=agent_in.model_fields_set,
    )



def delete_agent_controller(db: Session, agent_id: UUID) -> None:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )
    if agent_runtime.is_agent_executing(agent_id):
        raise HTTPException(status_code=409, detail="Stop the agent before deleting it")
    model.set_agent_stopped(db=db, agent_id=agent_id)
    model.delete_agent(db=db, agent=agent)


def run_agent_controller(
    db: Session,
    agent_id: UUID,
    run_in: AgentRunRequest,
) -> AgentRunResponse:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    db.expunge(agent)
    db.close()
    # execute_agent owns runtime registration and cleanup.
    exec_result = agent_runtime.execute_agent(
        agent_id=agent.id, initial_prompt=run_in.prompt, print_to_terminal=False
    )
    if exec_result.get("status") == "busy":
        raise HTTPException(status_code=409, detail="Agent already running")
    if "execution_id" not in exec_result:
        raise HTTPException(status_code=404, detail="Agent not found")

    return AgentRunResponse(
        execution_id=exec_result["execution_id"],
        agent_id=agent.id,
        status=exec_result["status"],
        response=exec_result["response"],
        tool_calls=exec_result.get("tool_calls", []),
        completed_at=datetime.now(timezone.utc),
    )


def run_agent_stream_controller(
    db: Session,
    agent_id: UUID,
    run_in: AgentRunRequest,
) -> Generator[str, None, None]:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    db.expunge(agent)
    db.close()
    event_queue: queue.Queue = queue.Queue()
    execution_done = threading.Event()
    cancel_event = threading.Event()

    def on_event(ev: dict[str, Any]):
        event_queue.put(ev)

    def worker():
        try:
            result = agent_runtime.execute_agent(
                agent_id=agent_id,
                initial_prompt=run_in.prompt,
                print_to_terminal=False,
                event_callback=on_event,
                cancel_event=cancel_event,
            )
            if "execution_id" not in result:
                on_event({"type": "error", "error": result.get("error", "Agent not found")})
        except Exception:
            logger.exception("Error in streaming agent worker for %s", agent_id)
            on_event({"type": "error", "error": "Agent execution failed."})
        finally:
            execution_done.set()

    worker_thread = threading.Thread(
        target=worker,
        daemon=True,
        name=f"AgentStream-{agent.id}",
    )
    worker_thread.start()

    last_ping = time.time()
    try:
        while not execution_done.is_set() or not event_queue.empty():
            try:
                ev = event_queue.get(timeout=0.25)
                yield f"data: {json.dumps(ev, default=str)}\n\n"
            except queue.Empty:
                pass

            # Send SSE keep-alive heartbeat comment every 5 seconds to prevent browser/proxy timeouts
            now = time.time()
            if now - last_ping >= 5.0:
                yield ": keep-alive\n\n"
                last_ping = now

        yield "data: [DONE]\n\n"

    except GeneratorExit:
        logger.info("Client disconnected from SSE stream for agent %s. Cancelling RuntimeThread.", agent.id)
        cancel_event.set()


def stop_agent_controller(
    db: Session,
    agent_id: UUID,
    stop_in: AgentStopRequest | None = None,
) -> AgentStopResponse:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )

    exec_id = agent_runtime.stop_agent_execution(agent.id, stop_in.execution_id if stop_in else None)
    if not exec_id:
        raise HTTPException(status_code=409, detail="No matching execution is running")

    return AgentStopResponse(
        execution_id=exec_id,
        agent_id=agent.id,
        status="stopping",
        message=f"Stop requested for agent '{agent.name}'",
        stopped_at=datetime.now(timezone.utc),
    )



def get_running_agents_controller(
    db: Session, owner_id: UUID,
) -> list[Agent]:
    return model.get_running_agents(db=db, owner_id=owner_id)


def get_agent_documents_controller(db: Session, agent_id: UUID) -> list[Document]:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )
    return agent.owned_documents


def get_available_tools_controller() -> list[dict[str, Any]]:
    from app.tools import TOOLS

    return [
        {
            "id": t["name"],
            "name": t["name"],
            "description": t.get("description", ""),
            "parameters": t.get("parameters", {}),
        }
        for t in TOOLS
    ]


def get_agent_actions_controller(
    db: Session,
    agent_id: UUID,
    limit: int = 50,
) -> list[dict[str, Any]]:
    agent = model.get_agent(db=db, agent_id=agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )
    actions = model.get_agent_actions(db=db, agent_id=agent_id, limit=limit)
    res = []
    for a in actions:
        t_calls = None
        if a.tool_calls:
            try:
                t_calls = json.loads(a.tool_calls) if isinstance(a.tool_calls, str) else a.tool_calls
            except Exception:
                t_calls = []
        res.append({
            "id": a.id,
            "agent_id": a.agent_id,
            "agent_name": a.agent_name,
            "execution_id": a.execution_id,
            "prompt": a.prompt,
            "final_output": a.final_output,
            "status": a.status,
            "tool_calls_count": a.tool_calls_count,
            "tool_calls": t_calls,
            "execution_time_seconds": a.execution_time_seconds,
            "created_at": a.created_at,
        })
    return res


def get_latest_agent_actions_controller(
    db: Session,
    owner_id: UUID,
    limit: int = 50,
) -> list[dict[str, Any]]:
    actions = model.get_latest_agent_actions(db=db, owner_id=owner_id, limit=limit)
    res = []
    for a in actions:
        t_calls = None
        if a.tool_calls:
            try:
                t_calls = json.loads(a.tool_calls) if isinstance(a.tool_calls, str) else a.tool_calls
            except Exception:
                t_calls = []
        res.append({
            "id": a.id,
            "agent_id": a.agent_id,
            "agent_name": a.agent_name,
            "execution_id": a.execution_id,
            "prompt": a.prompt,
            "final_output": a.final_output,
            "status": a.status,
            "tool_calls_count": a.tool_calls_count,
            "tool_calls": t_calls,
            "execution_time_seconds": a.execution_time_seconds,
            "created_at": a.created_at,
        })
    return res
