"""Browse My Drive and approve an explicit selection."""
from typing import Annotated

from fastapi import Query

from app.connectors import drive
from app.features.connections.account_routes import local_mode
from app.features.connections.routes import Database
from app.features.connections.selection_routes import selection_router

router, Current = selection_router(
    drive.PROVIDER, drive.Drive, drive.Selection, lambda entry: entry.file_id, drive.MAX_FILES,
)


@router.get("/{connection_id}/files")
def files(item: Current, db: Database, parent: Annotated[str, Query(pattern=drive.ID)] = "root",
          cursor: Annotated[str | None, Query(max_length=2048)] = None):
    with local_mode(db):
        return drive.Drive(db, item).browse(parent, cursor)
