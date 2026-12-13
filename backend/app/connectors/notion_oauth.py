"""Notion OAuth and bounded HTTPS transport. No secrets are sent to the console."""
import json
import os
from threading import Lock
from urllib.parse import urlencode
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
import httpx
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.connectors import consent
from app.connectors.consent import Missing, Unavailable
from database.models import Connection

API = "https://api.notion.com/v1"
VERSION = "2026-12-01"
_refresh_lock = Lock()


class Unauthorized(consent.Reauthorize):
    pass


def config(provider="notion"):
    try:
        client = os.environ["NOTION_CLIENT_ID"].strip()
        secret = os.environ["NOTION_CLIENT_SECRET"].strip()
        if provider == "notion" and client and secret:
            return client, secret, Fernet(os.environ["NOTION_TOKEN_KEY"].encode())
    except (KeyError, ValueError):
        pass
    raise consent.Configuration("Notion is not configured on this host.")


def request(method, path, *, token=None, **kwargs):
    headers = {"Notion-Version": VERSION, "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    else:
        client, secret, _ = config()
        kwargs["auth"] = (client, secret)
    try:
        with httpx.stream(method, API + path, headers=headers, timeout=5, follow_redirects=False,
                          trust_env=False, **kwargs) as response:
            if response.status_code == 400 and path == "/oauth/token":
                raise consent.Reauthorize("Notion rejected authorization. Check consent and reconnect.")
            if response.status_code == 401:
                raise Unauthorized("Notion authorization expired. Reconnect the workspace.")
            if response.status_code in (403, 404):
                raise Missing("Notion resource unavailable. Check sharing in Notion.")
            if response.status_code == 429:
                delay = response.headers.get("Retry-After", "")
                if delay.isascii() and delay.isdigit() and len(delay) <= 6:
                    raise Unavailable(f"Notion rate limit reached. Retry after {delay} seconds.")
                raise Unavailable("Notion rate limit reached. Try again later.")
            if response.status_code not in (200, 204):
                raise Unavailable("Notion request failed. Refresh and try again.")
            if path == "/oauth/revoke":
                return {}
            raw = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                raw.extend(chunk)
                if len(raw) > 1_500_000:
                    raise Unavailable("Notion response too large. Choose a smaller page.")
            result = json.loads(raw)
            if isinstance(result, dict):
                return result
    except (httpx.HTTPError, ValueError, RecursionError):
        pass
    raise Unavailable("Notion did not respond as expected. Try again later.")


def start(owner: UUID, session: UUID, provider: str) -> str:
    client, _, _ = config(provider)
    state = consent.begin(owner, session, provider)
    return API + "/oauth/authorize?" + urlencode(dict(
        client_id=client, owner="user", response_type="code",
        redirect_uri=consent.redirect(provider), state=state,
    ))


def _store(item: Connection, result: dict, previous: dict | None = None):
    client, _, key = config(item.provider)
    previous = previous or {}
    bot = result.get("bot_id", previous.get("bot"))
    workspace_id = result.get("workspace_id", previous.get("workspace_id"))
    access, refresh = result.get("access_token"), result.get("refresh_token")
    if not all(isinstance(value, str) and value for value in (access, refresh, bot, workspace_id)):
        raise Unavailable("Incomplete Notion consent. Reconnect the workspace.")
    if previous and (previous["bot"] != bot or previous["workspace_id"] != workspace_id):
        raise Unavailable("Notion workspace changed. Reconnect the workspace.")
    workspace = result.get("workspace_name") or previous.get("workspace") or "Notion workspace"
    data = dict(provider=item.provider, owner=str(item.owner_id), connection=str(item.id),
                client=client, workspace=str(workspace)[:160], workspace_id=workspace_id, bot=bot,
                access=access, refresh=refresh)
    item.encrypted_credentials = key.encrypt(json.dumps(data).encode()).decode()


def credentials(item: Connection) -> dict:
    client, _, key = config(item.provider)
    try:
        data = json.loads(key.decrypt(item.encrypted_credentials or ""))
        if (data["provider"] == "notion" and data["owner"] == str(item.owner_id)
                and data["connection"] == str(item.id) and data["client"] == client
                and data["access"] and data["refresh"] and data["workspace_id"] and data["bot"]):
            return data
    except (InvalidToken, ValueError, KeyError, TypeError):
        pass
    raise consent.Configuration("Notion credentials unavailable. Restore the original key or reconnect.")


def finish(item: Connection, session: UUID, ticket: str):
    flow = consent.consume(item, session, ticket)
    result = request("POST", "/oauth/token", json=dict(
        grant_type="authorization_code", code=flow.code, redirect_uri=consent.redirect(item.provider),
    ))
    _store(item, result)


def rotate(db: Session, item: Connection, rejected: str) -> str:
    # Persist the new token pair independently of the caller's grant and run.
    # A concurrent request in this process may already have renewed the pair.
    with _refresh_lock, Session(db.get_bind()) as renewal:
        current = renewal.get(Connection, item.id)
        if current is None:
            raise Unavailable("Notion disconnected.")
        data = credentials(current)
        if data["access"] != rejected:
            return data["access"]
        result = request("POST", "/oauth/token", json=dict(
            grant_type="refresh_token", refresh_token=data["refresh"],
        ))
        _store(current, result, data)
        try:
            renewal.commit()
        except StaleDataError:
            # Disconnect removed this account while Notion issued a new pair.
            renewal.rollback()
            try:
                revoke(result["access_token"])
            except Unavailable:
                pass
            raise Unavailable("Notion disconnected.") from None
        return result["access_token"]


def revoke(token: str):
    request("POST", "/oauth/revoke", json={"token": token})
