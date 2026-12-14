from asyncio import to_thread
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.router import router
from app.features.chat.turns import recover_chat_turns
from app.runtime.agent_runtime import agent_runtime
from app.runtime.recovery import recover_on_startup, runtime_owner
from database.database import init_db

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

@app.get("/")
def read_root():
    return {"Test": "Success"}


app.include_router(router)
