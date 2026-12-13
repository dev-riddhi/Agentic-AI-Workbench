"""Authenticated briefing examples and optional local-only model checks."""
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException
from httpx import Client, HTTPError, TimeoutException

from app.features.connections import preview
from app.features.connections.routes import Actor, Database, prevent_caching
from app.features.settings.model import get_is_testing
from app.runtime.model_runtime import model_runtime

router = APIRouter(prefix="/connections/briefing-preview", dependencies=[Depends(prevent_caching)])
_running = Lock()


@router.get("")
def examples(user: Actor) -> list[preview.Sample]:
    return [preview.sample("complete"), preview.sample("outage"), preview.sample("empty")]


@router.post("")
def evaluate(body: preview.Selection, user: Actor, db: Database) -> preview.Evaluation:
    if get_is_testing(db):
        raise HTTPException(409, "Turn off Gemini testing to evaluate a local model.")
    if not _running.acquire(blocking=False):
        raise HTTPException(429, "Another preview is running. Try again shortly.")
    try:
        return _local_evaluation(preview.sample(body.scenario))
    finally:
        _running.release()


def _local_evaluation(case: preview.Sample) -> preview.Evaluation:
    process = model_runtime.process
    model = model_runtime.current_model_name
    if not process or not model or not model_runtime.is_running():
        raise HTTPException(409, "Start a local model in Runtime, then try again.")
    endpoint = f"http://127.0.0.1:{model_runtime.port}/v1/chat/completions"
    deadline = monotonic() + 90

    def check_model():
        if process is not model_runtime.process or not model_runtime.is_running():
            raise HTTPException(409, "The local model changed. Run the check again.")
        if monotonic() >= deadline:
            raise HTTPException(504, "The local model took too long. Try a smaller model.")

    # Never use the generic chat fallback, provider credentials or a browser-supplied endpoint.
    with Client(trust_env=False, follow_redirects=False) as client:
        def respond(messages):
            check_model()
            payload = dict(messages=messages, temperature=0, max_tokens=512, stream=False)
            try:
                response = client.post(endpoint, json=payload, timeout=max(0.1, deadline - monotonic()))
                response.raise_for_status()
                choice = response.json()["choices"][0]
                if not isinstance(choice, dict) or choice.get("finish_reason") == "length":
                    raise ValueError
                answer = choice["message"]["content"]
                if not isinstance(answer, str) or not answer.strip() or len(answer) > 8192:
                    raise ValueError
            except TimeoutException:
                raise HTTPException(504, "The local model took too long. Try a smaller model.") from None
            except (HTTPError, KeyError, IndexError, ValueError, TypeError):
                raise HTTPException(503, "No usable response. Check that your local model is ready.") from None
            check_model()
            return answer

        return preview.evaluate(case, model, respond)
