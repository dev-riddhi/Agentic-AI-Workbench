from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.features.agent_outputs.schemas import AgentOutputResponse
from database.models import Agent, AgentOutput

Category = Literal["all", "pdf", "data", "json", "markdown", "other"]
FORMATS = {
    "pdf": ("pdf",),
    "data": ("csv", "xlsx", "xls", "tsv"),
    "json": ("json", "xml", "yaml", "yml"),
    "markdown": ("markdown", "md", "txt"),
}


class Author(BaseModel):
    id: UUID
    name: str


class OutputPage(BaseModel):
    items: list[AgentOutputResponse]
    agents: list[Author]
    counts: dict[str, int]
    total: int
    total_bytes: int


def output_page(db: Session, owner: UUID, agent_id: UUID | None, search: str,
                category: Category, skip: int, limit: int) -> OutputPage:
    filters = [Agent.owner_id == owner]
    if agent_id:
        filters.append(Agent.id == agent_id)
    if search.strip():
        filters.append(or_(*(column.icontains(search.strip(), autoescape=True) for column in (
            AgentOutput.title, AgentOutput.agent_name, Agent.name, AgentOutput.output_type,
            AgentOutput.file_path, AgentOutput.content_preview,
        ))))
    kind = case(*[(func.lower(AgentOutput.output_type).in_(formats), key)
                  for key, formats in FORMATS.items()], else_="other")
    # Tab counts reflect the agent and search across all pages.
    counts = dict.fromkeys(["all", *FORMATS, "other"], 0)
    total_bytes = 0
    summary = select(kind, func.count(), func.sum(AgentOutput.file_size)).select_from(
        AgentOutput).join(Agent).where(*filters).group_by(kind)
    for key, count, size in db.execute(summary):
        counts[key] = count
        counts["all"] += count
        total_bytes += size or 0
    if category != "all":
        filters.append(kind == category)
    page = select(AgentOutput).join(Agent).where(*filters).order_by(
        AgentOutput.created_at.desc(), AgentOutput.id.desc())
    agents = select(Agent.id, Agent.name).where(
        Agent.owner_id == owner, select(AgentOutput.id).where(AgentOutput.agent_id == Agent.id).exists(),
    ).order_by(Agent.name, Agent.id)
    return OutputPage(items=db.scalars(page.offset(skip).limit(limit)).all(),
                      agents=db.execute(agents).mappings().all(), counts=counts,
                      total=counts[category], total_bytes=total_bytes)
