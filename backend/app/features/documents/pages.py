from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from app.connectors import uploads
from app.features.documents.schemas import DocumentResponse
from database.models import Agent, AgentGrant, Connection, Document
from database.models.agent_documents import agent_documents


class AgentLink(BaseModel):
    id: UUID
    name: str


class DocumentItem(DocumentResponse):
    attached: list[AgentLink] = Field(default_factory=list)
    grants: list[AgentLink] = Field(default_factory=list)


class DocumentPage(BaseModel):
    items: list[DocumentItem]
    total: int


def document_page(db: Session, owner: UUID, search: str, skip: int, limit: int) -> DocumentPage:
    filters = [Document.owner_id == owner]
    if search.strip():
        filters.append(Document.name.icontains(search.strip(), autoescape=True))
    total = db.scalar(select(func.count()).select_from(Document).where(*filters))
    page = select(Document).where(*filters).order_by(Document.created_at.desc(), Document.id.desc())
    items = {row.id: DocumentItem.model_validate(row)
             for row in db.scalars(page.limit(limit).offset(skip))}
    if not items:
        return DocumentPage(items=[], total=total)

    links = select(agent_documents.c.document_id, Agent.id, Agent.name).join_from(
        agent_documents, Agent).where(
        Agent.owner_id == owner, agent_documents.c.document_id.in_(items.keys()),
    ).order_by(Agent.name, Agent.id)
    for doc_id, agent_id, name in db.execute(links):
        items[doc_id].attached.append(AgentLink(id=agent_id, name=name))

    # A pinned reference is a saved grant, even if the file revision has since changed.
    refs = func.json_each(AgentGrant.resources).table_valued("value")
    resource = func.substr(refs.c.value, 1, 36)
    grants = select(resource, Agent.id, Agent.name).select_from(AgentGrant).join(Agent).join(
        Connection, Connection.id == AgentGrant.connection_id).join(refs, true()).where(
        Connection.owner_id == owner, Agent.owner_id == owner, Connection.provider == uploads.PROVIDER,
        resource.in_([str(key) for key in items]),
    ).distinct().order_by(Agent.name, Agent.id)
    for doc_id, agent_id, name in db.execute(grants):
        items[UUID(doc_id)].grants.append(AgentLink(id=agent_id, name=name))
    return DocumentPage(items=list(items.values()), total=total)
