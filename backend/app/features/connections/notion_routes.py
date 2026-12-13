"""Title search and data source browsing for the authenticated owner."""
from pydantic import BaseModel, ConfigDict, Field

from app.connectors import notion
from app.features.connections.account_routes import local_mode
from app.features.connections.routes import Database
from app.features.connections.selection_routes import selection_router

router, Current = selection_router(
    notion.PROVIDER, notion.Workspace, notion.Selection, lambda entry: entry.page_id, notion.MAX_PAGES,
)


class Browse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    source: str | None = Field(default=None, pattern=notion.ID)
    query: str = Field(default="", max_length=120)
    cursor: str | None = Field(default=None, max_length=2048)


@router.post("/{connection_id}/browse")
def browse(item: Current, db: Database, body: Browse):
    with local_mode(db):
        return notion.Workspace(db, item).browse(body.source, body.query.strip(), body.cursor)
