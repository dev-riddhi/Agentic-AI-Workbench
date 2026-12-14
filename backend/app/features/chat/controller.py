from collections.abc import Generator
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import cast
from uuid import UUID

from fastapi import HTTPException, status
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from app import network
from app.features.settings.model import get_is_testing
from app.features.chat.schemas import (
    ChatCreateRequest,
    ConversationResponse,
    ConversationSummary,
    SendMessageRequest,
)
from app.runtime.model_runtime import model_runtime
from app.features.chat import turns
from database.models.ai_model import AIModel
from database.models.conversation import Conversation

logger = logging.getLogger(__name__)


def _ensure_model_running(model: AIModel, *, is_testing: bool, is_admin: bool) -> None:
    """Ensures that the model server is actively running and ready to accept inference requests."""
    if is_testing:
        return  # Bypass llama-server check when is_testing is True in settings table

    runtime_status = model_runtime.get_status()
    expected = (Path(__file__).resolve().parents[3] / model.file_path).resolve()

    def matches() -> bool:
        path = runtime_status.get("model_path")
        return bool(runtime_status.get("running") and path and Path(path).resolve() == expected)

    if not matches():
        if not is_admin:
            raise HTTPException(status_code=409, detail="Ask an administrator to start the selected model.")
        try:
            logger.info("Attempting auto-start for model %s (%s)", model.name, model.id)
            model_runtime.start(model_identifier=model.id, wait_ready=True, timeout=25.0)
            runtime_status = model_runtime.get_status()
        except Exception as exc:
            logger.warning("Could not auto-start model runtime: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Model server for '{model.name}' is not running. "
                    "Please start the model from the Model Hub or Runtime dashboard."
                ),
            )

    if not matches() or not runtime_status.get("ready"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="llama-server is still loading weights into memory. Please retry in a few seconds.",
        )


def _build_api_messages(messages: list[dict], system_prompt: str | None = None) -> list[dict]:
    """Prepares structured messages list including system prompt for llama-server."""
    api_messages = []
    sys_prompt = (
        system_prompt
        or "You are a helpful, knowledgeable, and concise local AI assistant."
    )
    api_messages.append({"role": "system", "content": sys_prompt})
    incomplete = {m["turn_id"] for m in messages if m.get("turn_id") and m.get("interrupted")}
    for m in messages:
        if m.get("interrupted") or m.get("turn_id") in incomplete:
            continue
        api_messages.append({
            "role": m.get("role", "user"),
            "content": m.get("content", ""),
        })
    return api_messages


def list_conversations_controller(
    db: Session,
    user_id: UUID,
    model_id: UUID | None = None,
) -> list[ConversationSummary]:
    query = select(Conversation).where(Conversation.user_id == user_id)
    if model_id is not None:
        query = query.where(Conversation.model_id == model_id)
    query = query.order_by(desc(Conversation.updated_at))

    rows = db.scalars(query).all()
    summaries: list[ConversationSummary] = []
    for conv in rows:
        msgs = conv.messages or []
        last_content = None
        if msgs:
            last_content = msgs[-1].get("content")
            if last_content and len(last_content) > 80:
                last_content = last_content[:77] + "..."

        summaries.append(
            ConversationSummary(
                id=conv.id,
                model_id=conv.model_id,
                model_name=conv.model.name if conv.model else None,
                title=conv.title or "New Conversation",
                message_count=len(msgs),
                last_message=last_content,
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            )
        )
    return summaries


def create_conversation_controller(
    db: Session,
    user_id: UUID,
    req: ChatCreateRequest,
) -> ConversationResponse:
    model = db.get(AIModel, req.model_id)
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AI Model '{req.model_id}' was not found in the database.",
        )

    title = req.title.strip() if req.title and req.title.strip() else f"Chat with {model.name}"
    messages: list[dict] = []

    now_iso = datetime.now(timezone.utc).isoformat()
    if req.initial_message and req.initial_message.strip():
        messages.append({
            "role": "user",
            "content": req.initial_message.strip(),
            "timestamp": now_iso,
        })

    conv = Conversation(
        user_id=user_id,
        model_id=model.id,
        title=title,
        messages=messages,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    return turns.snapshot(conv)


def get_conversation_controller(db: Session, user_id: UUID, conversation_id: UUID) -> ConversationResponse:
    return turns.snapshot(turns.owned(db, user_id, conversation_id))


def delete_conversation_controller(db: Session, user_id: UUID, conversation_id: UUID) -> dict:
    result = db.execute(delete(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user_id,
        Conversation.active_turn_id.is_(None),
    ))
    if not result.rowcount:
        turns.owned(db, user_id, conversation_id)
        raise HTTPException(409, "Wait for the current reply to finish before deleting this conversation.")
    db.commit()
    return {"success": True, "id": str(conversation_id)}


def prepare(db: Session, user_id: UUID, conversation_id: UUID, req: SendMessageRequest,
            is_admin: bool) -> turns.Turn | ConversationResponse:
    row = turns.owned(db, user_id, conversation_id)
    previous = turns.existing(row, req)
    if previous:
        return previous
    if not row.model:
        raise HTTPException(400, "This conversation has no available model.")
    testing = get_is_testing(db)
    _ensure_model_running(row.model, is_testing=testing, is_admin=is_admin)
    return turns.claim(db, row, req, testing)


def generate(turn: turns.Turn, *, stream: bool) -> Generator[str, None, None]:
    req = turn.req
    options = dict(temperature=req.temperature, max_tokens=req.max_tokens)
    if turn.testing:
        # Keep the existing hosted-provider boundary. Earlier local messages stay local.
        from app.llm import gemini
        if stream:
            yield from gemini.stream_chat(prompt=req.message, system_prompt=req.system_prompt, **options)
        else:
            yield gemini.chat(prompt=req.message, system_prompt=req.system_prompt, **options)
        return

    messages = _build_api_messages(turn.messages[:-1], req.system_prompt)
    base = network.runtime_url(model_runtime.host, model_runtime.port, "/v1")
    timeout = 120 if stream else 60
    with OpenAI(base_url=base, api_key="llama-cpp", timeout=timeout, max_retries=0,
                **network.inference_options(base, timeout)) as client:
        response = client.chat.completions.create(
            model=turn.model_name, messages=cast(list[ChatCompletionMessageParam], messages),
            stream=stream, **options,
        )
        if not stream:
            message = response.choices[0].message
            yield message.content or getattr(message, "reasoning_content", None) or ""
            return
        for chunk in response:
            if chunk.choices:
                delta = chunk.choices[0].delta
                yield delta.content or getattr(delta, "reasoning_content", None) or ""


def interrupt(turn: turns.Turn):
    if turn.finished:
        return
    try:
        turn.save("interrupted" if turn.messages[-1]["content"] else "failed")
    except Exception:
        logger.error("Chat turn %s needs startup recovery", turn.req.turn_id)


def send_message_controller(db: Session, user_id: UUID, conversation_id: UUID, req: SendMessageRequest,
                            is_admin: bool = False) -> ConversationResponse:
    turn = prepare(db, user_id, conversation_id, req, is_admin)
    if isinstance(turn, ConversationResponse):
        return turn
    try:
        answer = "".join(generate(turn, stream=False))
        if not answer.strip():
            raise ValueError("Empty model reply")
        turn.messages[-1]["content"] = answer
        turn.save("completed")
        return turn.result()
    except Exception as exc:
        interrupt(turn)
        raise HTTPException(502, "Could not confirm a complete reply. Check conversation history.") from exc


def frame(**event) -> str:
    return f"data: {json.dumps(event)}\n\n"


def stream_message_controller(turn: turns.Turn | ConversationResponse, turn_id: UUID) -> Generator[str, None, None]:
    key = str(turn_id)
    if isinstance(turn, ConversationResponse):
        yield frame(turn_id=key, done=True, conversation=turn.model_dump(mode="json"), replayed=True)
    else:
        try:
            yield frame(turn_id=key, started=True)
            for token in generate(turn, stream=True):
                if token:
                    turn.append(token)
                    yield frame(turn_id=key, token=token)
            if not turn.messages[-1]["content"].strip():
                raise ValueError("Empty model reply")
            turn.save("completed")
            yield frame(turn_id=key, done=True, conversation=turn.result().model_dump(mode="json"))
        except Exception:
            interrupt(turn)
            yield frame(turn_id=key, error="Reply interrupted. Check conversation history.")
        finally:
            interrupt(turn)
    yield "data: [DONE]\n\n"
