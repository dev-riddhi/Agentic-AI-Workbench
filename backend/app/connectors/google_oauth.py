"""Single-process, loopback OAuth for read-only Google connectors."""
import base64
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import os
import re
import secrets
from threading import Lock
import time
from urllib.parse import urlencode
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
import httpx

from database.models import Connection

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE = "https://oauth2.googleapis.com"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
DRIVE_API = "https://www.googleapis.com/drive/v3"
SCOPES = {"gmail": SCOPE, "drive": "https://www.googleapis.com/auth/drive.readonly"}


def redirect(provider: str) -> str:
    return f"http://127.0.0.1:8000/api/v1/connections/{provider}/callback"


class Unavailable(Exception):
    """Only static messages defined here or in the Google adapters may cross the API."""


class Missing(Unavailable):
    """A missing resource can be omitted while listing a saved selection."""


def config(provider: str = "gmail"):
    if provider not in SCOPES:
        raise Unavailable("Unknown Google provider.")
    prefix = provider.upper()
    try:
        client = os.environ[prefix + "_CLIENT_ID"].strip()
        secret = os.environ[prefix + "_CLIENT_SECRET"].strip()
        if provider == "drive" and client == os.getenv("GMAIL_CLIENT_ID", "").strip():
            raise Unavailable("Use a dedicated Google Drive project.")
        if client and secret:
            return client, secret, Fernet(os.environ[prefix + "_TOKEN_KEY"].encode())
    except (KeyError, ValueError):
        pass
    raise Unavailable("Google access is not configured on this host.")


def request(method: str, url: str, *, media: bool = False, **kwargs) -> dict | bytes:
    """Only call fixed Google endpoints. Never log response bodies, headers or form fields."""
    try:
        with httpx.stream(method, url, timeout=5, follow_redirects=False, trust_env=False, **kwargs) as response:
            if response.status_code == 404:
                raise Missing("Google resource no longer available.")
            if response.status_code == 429:
                raise Unavailable("Google rate limit reached. Try again later.")
            if response.status_code in (400, 401, 403):
                raise Unavailable("Google denied access. Check consent and reconnect.")
            if response.status_code != 200:
                raise Unavailable("Google request failed. Refresh and try again.")
            if url == GOOGLE + "/revoke":
                return {}
            raw = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                raw.extend(chunk)
                if len(raw) > (256 * 1024 if media else 2_000_000):
                    raise Unavailable("Google response too large. Choose a smaller source.")
            if media:
                return bytes(raw)
            result = json.loads(raw)
            if isinstance(result, dict):
                return result
    except (httpx.HTTPError, ValueError, RecursionError):
        pass
    raise Unavailable("Google did not respond as expected. Try again later.")


@dataclass(frozen=True)
class Consent:
    owner: UUID
    session: UUID
    verifier: str
    expires: float
    provider: str
    code: str = ""


# State, verifier and one-use callback tickets expire on restart or in ten minutes.
_pending: dict[str, Consent] = {}
_lock = Lock()


def start(owner: UUID, session: UUID, provider: str = "gmail") -> str:
    client, _, _ = config(provider)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
    now = time.monotonic()
    with _lock:
        for key, flow in list(_pending.items()):
            if flow.expires <= now or (flow.session == session and flow.provider == provider):
                del _pending[key]
        if len(_pending) >= 128:
            raise Unavailable("Too many pending connections. Try later.")
        _pending[state] = Consent(owner, session, verifier, now + 600, provider)
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(
        client_id=client, redirect_uri=redirect(provider), response_type="code", scope=SCOPES[provider],
        access_type="offline", prompt="consent", state=state,
        code_challenge=challenge, code_challenge_method="S256",
    ))


def callback(state: str, code: str, provider: str = "gmail") -> str:
    """Hand off only a random ticket. A valid Workbench session must still complete consent."""
    with _lock:
        flow = _pending.pop(state, None)
        if not flow or flow.provider != provider or flow.code or flow.expires <= time.monotonic() or not 0 < len(code) <= 4096:
            return "denied"
        ticket = secrets.token_urlsafe(32)
        _pending[ticket] = replace(flow, code=code)
        return ticket


def _tokens(provider: str, **params) -> dict:
    client, secret, _ = config(provider)
    data = request("POST", GOOGLE + "/token", data=dict(client_id=client, client_secret=secret, **params))
    if not isinstance(data.get("access_token"), str) or not data["access_token"]:
        raise Unavailable("Google access token missing. Reconnect the account.")
    if data.get("scope", SCOPES[provider]) != SCOPES[provider]:
        raise Unavailable("Unexpected Google permissions. Check the OAuth client.")
    return data


def seal(item: Connection, email: str, refresh: str) -> str:
    client, _, key = config(item.provider)
    payload = dict(provider=item.provider, connection=str(item.id), owner=str(item.owner_id),
                   client=client, email=email, refresh=refresh)
    return key.encrypt(json.dumps(payload).encode()).decode()


def credentials(item: Connection) -> dict:
    client, _, key = config(item.provider)
    try:
        data = json.loads(key.decrypt(item.encrypted_credentials or ""))
        # Credentials created before Drive support belonged exclusively to Gmail.
        if (data.get("provider", "gmail") == item.provider
                and data["owner"] == str(item.owner_id) and data["connection"] == str(item.id)
                and data["client"] == client and data["refresh"] and data["email"]):
            return data
    except (InvalidToken, ValueError, KeyError, TypeError):
        pass
    raise Unavailable("Google credentials unavailable. Restore the original key or reconnect.")


def finish(item: Connection, session: UUID, ticket: str):
    with _lock:
        flow = _pending.pop(ticket, None)
    if (not flow or not flow.code or flow.expires <= time.monotonic()
            or flow.provider != item.provider or flow.owner != item.owner_id or flow.session != session):
        raise Unavailable("Consent expired or session changed. Start again.")
    data = _tokens(item.provider, grant_type="authorization_code", code=flow.code,
                   redirect_uri=redirect(item.provider), code_verifier=flow.verifier)
    refresh = data.get("refresh_token")
    if data.get("scope") != SCOPES[item.provider] or not isinstance(refresh, str) or not refresh:
        raise Unavailable("Read-only offline access was not granted. Reconnect the account.")
    headers = {"Authorization": "Bearer " + data["access_token"]}
    if item.provider == "drive":
        profile = request("GET", DRIVE_API + "/about", headers=headers, params={"fields": "user(emailAddress)"}).get("user", {})
    else:
        profile = request("GET", API + "/profile", headers=headers)
    email = profile.get("emailAddress")
    if not isinstance(email, str) or not re.fullmatch(r"[^@\s]+@[^@\s]+", email):
        raise Unavailable("Could not verify Google account.")
    item.encrypted_credentials = seal(item, email, refresh)


def access_token(item: Connection) -> str:
    data = credentials(item)
    tokens = _tokens(item.provider, grant_type="refresh_token", refresh_token=data["refresh"])
    if tokens.get("refresh_token") and tokens["refresh_token"] != data["refresh"]:
        item.encrypted_credentials = seal(item, data["email"], tokens["refresh_token"])
    return tokens["access_token"]


def revoke(refresh: str):
    request("POST", GOOGLE + "/revoke", data={"token": refresh})
