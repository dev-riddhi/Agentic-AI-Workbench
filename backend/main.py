from asyncio import to_thread
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app import network
from app.features.user.session import ORIGINS
from app.router import router
from app.features.chat.turns import recover_chat_turns
from app.runtime.agent_runtime import agent_runtime
from app.runtime.recovery import recover_on_startup, runtime_owner
from database.database import init_db

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    network.mode()
    with runtime_owner():
        init_db()
        recover_on_startup()
        recover_chat_turns()
        agent_runtime.startup()
        try:
            yield
        finally:
            await to_thread(agent_runtime.shutdown)


app = FastAPI(lifespan=lifespan)

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Validation details can include submitted passwords, reset codes and tokens.
    if request.url.path.startswith(("/api/v1/users/", "/api/v1/teams")):
        detail = "Check the account details and try again."
        if any("less predictable" in e["msg"] for e in exc.errors()):
            detail = "Choose a less predictable passphrase."
        return JSONResponse({"detail": detail}, status_code=422,
                            headers={"Cache-Control": "no-store"})
    return await request_validation_exception_handler(request, exc)


app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

@app.get("/")
def read_root():
    return {"Test": "Success"}


app.include_router(router)
