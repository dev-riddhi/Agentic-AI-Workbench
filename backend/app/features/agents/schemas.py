from collections.abc import Iterable
from typing import Any
from datetime import datetime
from uuid import UUID

from app.datetime_utils import UTCDateTime
from app.runtime.run_history import RunContext
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from app.features.ai_model.schemas import AIModelResponse


class AvailableToolResponse(BaseModel):
    id: str
    name: str
    description: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)


class ToolResponse(BaseModel):
    id: str | UUID | None = None
    name: str
    description: str | None = None
    handler: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)


class DocumentResponse(BaseModel):
    id: UUID
    name: str
    file_path: str
    mime_type: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


from database.models.agent import AgentTrigger


class AgentBase(BaseModel):
    name: str
    description: str | None = None
    instructions: str = Field(
        ...,
        validation_alias=AliasChoices("instructions", "system_instructions"),
    )
    model_id: UUID = Field(
        ...,
        validation_alias=AliasChoices("model_id", "ai_model_id"),
    )
    trigger: AgentTrigger = Field(
        default=AgentTrigger.MANUAL,
        validation_alias=AliasChoices("trigger", "trigger_type"),
    )
    schedule: str | None = None
    max_execution_time: int = 10
    max_tool_calls: int = 50
    concurrency: int = 1
    retries: int = 3


class AgentCreate(AgentBase):
    tools: list[str] = []
    document_ids: list[UUID] = []


class AgentUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    instructions: str | None = Field(
        None,
        validation_alias=AliasChoices("instructions", "system_instructions"),
    )
    model_id: UUID | None = Field(
        None,
        validation_alias=AliasChoices("model_id", "ai_model_id"),
    )
    trigger: AgentTrigger | None = Field(
        None,
        validation_alias=AliasChoices("trigger", "trigger_type"),
    )
    schedule: str | None = None
    max_execution_time: int | None = None
    max_tool_calls: int | None = None
    concurrency: int | None = None
    retries: int | None = None
    tools: list[str] | None = None
    document_ids: list[UUID] | None = None

    @field_validator("model_id", mode="before")
    @classmethod
    def validate_model_id(cls, v: Any) -> Any:
        if v == "" or v is None:
            return None
        return v

    @field_validator("schedule", mode="before")
    @classmethod
    def validate_schedule(cls, v: Any) -> Any:
        if v == "":
            return None
        return v

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Any) -> Any:
        if v == "":
            return None
        return v


class AgentResponse(BaseModel):
    id: UUID
    owner_id: UUID
    name: str
    description: str | None = None
    instructions: str
    model_id: UUID
    model: str | None = None
    ai_model: AIModelResponse | None = None
    trigger: AgentTrigger = AgentTrigger.MANUAL
    schedule: str | None = None
    max_execution_time: int = 10
    max_tool_calls: int = 50
    concurrency: int = 1
    retries: int = 3
    is_running: bool = False
    created_at: UTCDateTime
    updated_at: UTCDateTime
    tools: list[ToolResponse] = []
    next_run_at: UTCDateTime | None = None
    documents: list[DocumentResponse] = Field(default_factory=list, validation_alias="owned_documents")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("tools", mode="before")
    @classmethod
    def serialize_tools(cls, v: Iterable[object]) -> list[dict[str, object]]:
        if not v:
            return []
        try:
            from app.tools import TOOL_DESCRIPTIONS, TOOLS
            tool_params = {t["name"]: t.get("parameters", {}) for t in TOOLS}
        except ImportError:
            TOOL_DESCRIPTIONS = {}
            tool_params = {}

        res = []
        for item in v:
            if isinstance(item, str):
                res.append({
                    "id": item,
                    "name": item,
                    "description": TOOL_DESCRIPTIONS.get(item),
                    "handler": item,
                    "parameters": tool_params.get(item, {}),
                })
            elif hasattr(item, "tool_name"):
                name = item.tool_name
                res.append({
                    "id": name,
                    "name": name,
                    "description": TOOL_DESCRIPTIONS.get(name),
                    "handler": name,
                    "parameters": tool_params.get(name, {}),
                })
            elif hasattr(item, "name"):
                name = item.name
                res.append({
                    "id": str(getattr(item, "id", name)),
                    "name": name,
                    "description": getattr(item, "description", None) or TOOL_DESCRIPTIONS.get(name),
                    "handler": getattr(item, "handler", name),
                    "parameters": getattr(item, "parameters", None) or tool_params.get(name, {}),
                })
            elif isinstance(item, dict):
                d = dict(item)
                name = d.get("name") or d.get("id")
                if name and not d.get("description"):
                    d["description"] = TOOL_DESCRIPTIONS.get(name)
                if name and not d.get("parameters"):
                    d["parameters"] = tool_params.get(name, {})
                res.append(d)
        return res


class AgentRunRequest(BaseModel):
    prompt: str | None = None
    conversation_id: UUID | None = None
    auto_restart: bool = True


class AgentRunResponse(BaseModel):
    run_context: RunContext | None = None
    error: str | None = None
    execution_id: UUID
    agent_id: UUID
    status: str
    response: str
    tool_calls: list[dict] = []
    completed_at: UTCDateTime


class AgentStopRequest(BaseModel):
    execution_id: UUID | None = None


class AgentStopResponse(BaseModel):
    execution_id: UUID | None = None
    agent_id: UUID
    status: str = "stopped"
    message: str = "Agent execution stopped successfully"
    stopped_at: UTCDateTime


class AgentActionResponse(BaseModel):
    run_context: RunContext | None = None
    id: UUID
    agent_id: UUID | None = None
    agent_name: str | None = None
    execution_id: str | None = None
    prompt: str | None = None
    final_output: str
    status: str = "completed"
    tool_calls_count: int = 0
    tool_calls: list[dict[str, Any]] | None = None
    execution_time_seconds: float | None = None
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)
