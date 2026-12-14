"""Single-producer SSE buffer. A stalled reader never holds up agent execution."""
import asyncio
import json
import queue
from threading import Event
from time import monotonic

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

MAX_FRAMES = 32
FRAME_LIMIT = 64 * 1024
TERMINAL_LIMIT = 1024 * 1024
SEND_TIMEOUT = 15


def _frame(event: dict) -> str:
    # ASCII escapes make the character and wire byte counts identical.
    return "data: " + json.dumps(event, default=str, ensure_ascii=True, allow_nan=False) + "\n\n"


class StreamBuffer:
    def __init__(self):
        self.frames: queue.Queue[str] = queue.Queue(MAX_FRAMES)
        self.finished = Event()
        self.terminal: str | None = None
        self.skipped = 0

    def publish(self, event: dict) -> None:
        if self.terminal is not None:
            return
        if event["type"] in ("completed", "error"):
            # Only the worker writes this slot. Readers wait for finished before accessing it.
            event = {**event, "skipped_events": self.skipped}
            try:
                frame = _frame(event)
            except ValueError:
                frame = ""
            if not frame or len(frame) > TERMINAL_LIMIT:
                summary = {key: event[key] for key in (
                    "type", "status", "execution_id", "action_id", "agent_id", "skipped_events",
                ) if key in event}
                summary["details_omitted"] = True
                summary["error"] = (event.get("error") or "")[:2048]
                answer = event.get("response") or ""
                summary["response"] = answer
                frame = _frame(summary)
                if len(frame) > TERMINAL_LIMIT:
                    frame = _frame({**summary, "response": answer[:32768], "truncated": True})
            self.terminal = frame
            return

        if self.frames.full():
            self.skipped += 1
            return
        try:
            frame = _frame(event)
        except ValueError:
            frame = ""
        if not frame or len(frame) > FRAME_LIMIT:
            if event["type"] != "agent_started":
                self.skipped += 1
                return
            frame = _frame({"type": "agent_started", "execution_id": event["execution_id"],
                            "agent_id": event["agent_id"], "details_omitted": True})
        self.frames.put_nowait(frame)

    def read(self):
        ping = monotonic()
        while not self.finished.is_set() or not self.frames.empty():
            try:
                yield self.frames.get(timeout=0.25)
            except queue.Empty:
                if monotonic() - ping >= 5:
                    yield ": keep-alive\n\n"
                    ping = monotonic()
        yield self.terminal or _frame({"type": "error", "status": "unconfirmed",
                                       "error": "Run outcome unavailable. Check history."})
        yield "data: [DONE]\n\n"


class AgentStreamResponse(StreamingResponse):
    """Signal cancellation even if ASGI abandons the synchronous iterator during a write."""

    def __init__(self, content, cancel: Event):
        self.cancel = cancel
        super().__init__(content, media_type="text/event-stream", headers={
            "Cache-Control": "no-store", "X-Accel-Buffering": "no",
        })

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def bounded_send(message):
            async with asyncio.timeout(SEND_TIMEOUT):
                await send(message)

        try:
            await super().__call__(scope, receive, bounded_send)
        finally:
            self.cancel.set()
