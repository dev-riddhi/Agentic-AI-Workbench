"""Limits and origin checks for the single-process workstation API."""
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import math
import os
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request, Response

ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000",
           "http://localhost:8000", "http://127.0.0.1:8000"]
if extra := os.getenv("WORKBENCH_UI_ORIGIN"):
    ORIGINS.append(extra.rstrip("/"))
COOKIE = "workbench_refresh"
PATH = "/api/v1/users/session"
WINDOW = 60
MAX_KEYS = 4096


@dataclass
class Window:
    until: float
    attempts: int = 0


class Attempts:
    """Reserve a slot before verification, including concurrent requests."""
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()

    @contextmanager
    def check(self, request: Request, account: str | None = None):
        host = request.client.host if request.client else "unknown"
        category = "login" if account is not None else "refresh"
        keys = [((category, host), 30)]
        if account is not None:
            keys.append((("account", sha256(account.casefold().encode()).digest()), 6))
        with self.lock:
            now = monotonic()
            while self.buckets and next(iter(self.buckets.values())).until <= now:
                self.buckets.popitem(last=False)
            reserved = []
            for key, limit in keys:
                bucket = self.buckets.get(key)
                if bucket is None and len(self.buckets) < MAX_KEYS:
                    bucket = self.buckets[key] = Window(now + WINDOW)
                if bucket is None or bucket.attempts >= limit:
                    retry = math.ceil(bucket.until - now) if bucket else WINDOW
                    raise HTTPException(429, "Too many attempts. Try again shortly.",
                                        headers={"Retry-After": str(retry)})
                reserved.append(bucket)
            for bucket in reserved:
                bucket.attempts += 1
        yield
        # Successful calls do not consume the failure allowance.
        with self.lock:
            for bucket in reserved:
                bucket.attempts -= 1


attempts = Attempts()


def browser_origin(request: Request):
    if request.headers.get("origin") not in ORIGINS or request.headers.get("x-workbench") != "console":
        raise HTTPException(403, "Unrecognized console origin.")


def cookie_token(request: Request) -> str:
    from secrets import compare_digest

    raw = request.cookies.get(COOKIE, "")
    marker = request.headers.get("x-workbench-session", "")
    if not raw or not marker.isascii() or not compare_digest(sha256(raw.encode()).hexdigest(), marker):
        raise HTTPException(401, "Invalid or expired session")
    return raw


def browser_tokens(request: Request, response: Response, tokens):
    response.set_cookie(COOKIE, tokens.refresh_token, path=PATH, httponly=True,
                        samesite="strict", secure=request.url.scheme == "https")
    return dict(access_token=tokens.access_token, expires_in=tokens.expires_in,
                token_type=tokens.token_type, session_marker=sha256(tokens.refresh_token.encode()).hexdigest())
