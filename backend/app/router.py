from fastapi.routing import APIRouter

from app.features.automation.routes import editor_router, router as automation_router
from app.connectors.work_oauth import LABELS
from app.features.connections.work_routes import work_router
from app.features.agents.routes import router as agent_router
from app.features.ai_model.routes import router as ai_model_router
from app.features.connections.preview_routes import router as preview_router
from app.features.connections.github_routes import router as github_router
from app.features.connections.calendar_routes import router as calendar_router
from app.features.connections.notion_routes import router as notion_router
from app.features.connections.drive_routes import router as drive_router
from app.features.connections.gmail_routes import router as gmail_router
from app.features.connections.routes import router as connections_router
from app.features.chat.routes import router as chat_router
from app.features.documents.search_routes import router as search_router
from app.features.documents.routes import router as document_router
from app.features.runtime.routes import router as runtime_router
from app.features.settings.routes import router as settings_router
from app.features.teams.routes import router as team_router
from app.features.teams.agents import router as shared_router
from app.features.user.routes import router as user_router
from app.features.notifications.routes import router as notifications_router
from app.features.agent_outputs.routes import router as outputs_router

router = APIRouter(prefix="/api/v1")

router.include_router(automation_router, tags=["automation"])
router.include_router(editor_router, tags=["calendar edits"])
router.include_router(user_router, tags=["user"])
router.include_router(team_router, tags=["teams"])
router.include_router(shared_router, tags=["shared agents"])
router.include_router(agent_router, tags=["agent"])
router.include_router(preview_router, tags=["connections"])
router.include_router(github_router, tags=["github"])
router.include_router(calendar_router, tags=["calendar"])
router.include_router(notion_router, tags=["notion"])
router.include_router(drive_router, tags=["drive"])
router.include_router(gmail_router, tags=["gmail"])
for provider in LABELS:
    router.include_router(work_router(provider), tags=[provider])
router.include_router(connections_router, tags=["connections"])
router.include_router(chat_router, tags=["chat"])
router.include_router(search_router, tags=["documents"])
router.include_router(document_router, tags=["document"])
router.include_router(ai_model_router, tags=["ai_model"])
router.include_router(runtime_router, tags=["runtime"])
router.include_router(settings_router, tags=["settings"])
router.include_router(notifications_router, tags=["notifications"])
router.include_router(outputs_router, tags=["agent_outputs"])

