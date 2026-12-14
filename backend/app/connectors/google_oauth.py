"""Single-process, loopback OAuth for Google accounts with independent consent per capability."""
import base64
from hashlib import sha256
import json
import os
import re
import secrets
from urllib.parse import urlencode
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
import httpx

from app import network
from app.connectors import consent
from app.connectors.consent import Missing, Unavailable, redirect
from database.models import Connection

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE = "https://oauth2.googleapis.com"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
DRIVE_API = "https://www.googleapis.com/drive/v3"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
SCOPES = {
    "gmail": SCOPE,
    "calendar_edit": ("https://www.googleapis.com/auth/calendar.calendarlist.readonly "
                      "https://www.googleapis.com/auth/calendar.events.owned"),
    "drive": "https://www.googleapis.com/auth/drive.readonly",
    "calendar": ("https://www.googleapis.com/auth/calendar.calendarlist.readonly "
                 "https://www.googleapis.com/auth/calendar.events.readonly"),
}


class PreconditionFailed(Unavailable):
    pass


def config(provider: str = "gmail"):
    if provider not in SCOPES:
        raise Unavailable("Unknown Google provider.")
    prefix = provider.upper()
    try:
        client = os.environ[prefix + "_CLIENT_ID"].strip()
        secret = os.environ[prefix + "_CLIENT_SECRET"].strip()
        if provider == "calendar_edit" and any(
                client == os.getenv(other.upper() + "_CLIENT_ID", "").strip() for other in SCOPES if other != provider):
            raise consent.Configuration("Use a separate project for calendar changes.")
        if provider == "drive" and client == os.getenv("GMAIL_CLIENT_ID", "").strip():
            raise consent.Configuration("Use a dedicated Google Drive project.")
        if provider == "calendar" and client in {
            os.getenv("GMAIL_CLIENT_ID", "").strip(), os.getenv("DRIVE_CLIENT_ID", "").strip()
        }:
            raise consent.Configuration("Use a dedicated Google Calendar project.")
        if client and secret:
            return client, secret, Fernet(os.environ[prefix + "_TOKEN_KEY"].encode())
    except (KeyError, ValueError):
        pass
    raise consent.Configuration("Google access is not configured on this host.")


def request(method: str, url: str, *, media: bool = False, **kwargs) -> dict | bytes:
    if network.local_only():
        raise consent.Unavailable(network.BLOCKED)
    """Only call fixed Google endpoints. Never log response bodies, headers or form fields."""
    try:
        with httpx.stream(method, url, timeout=5, follow_redirects=False, trust_env=False, **kwargs) as response:
            if method == "PATCH" and response.status_code == 412:
                raise PreconditionFailed("Calendar event changed. Review it again.")
            if response.status_code == 404:
                raise Missing("Google resource no longer available.")
            if response.status_code == 429:
                raise Unavailable("Google rate limit reached. Try again later.")
            if response.status_code == 401 or (response.status_code == 400 and url == GOOGLE + "/token"):
                raise consent.Reauthorize("Google denied access. Check consent and reconnect.")
            if response.status_code == 403:
                raise consent.Denied("Google denied access. Check permissions or try again later.")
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


def start(owner: UUID, session: UUID, provider: str = "gmail") -> str:
    if network.local_only():
        raise consent.Unavailable(network.BLOCKED)
    client, _, _ = config(provider)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = consent.begin(owner, session, provider, verifier)
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(
        client_id=client, redirect_uri=redirect(provider), response_type="code", scope=SCOPES[provider],
        access_type="offline", prompt="consent", state=state,
        code_challenge=challenge, code_challenge_method="S256",
    ))


def _tokens(provider: str, **params) -> dict:
    client, secret, _ = config(provider)
    data = request("POST", GOOGLE + "/token", data=dict(client_id=client, client_secret=secret, **params))
    if not isinstance(data.get("access_token"), str) or not data["access_token"]:
        raise Unavailable("Google access token missing. Reconnect the account.")
    scopes = data.get("scope", SCOPES[provider])
    if not isinstance(scopes, str) or set(scopes.split()) != set(SCOPES[provider].split()):
        raise consent.Reauthorize("Unexpected Google permissions. Check the OAuth client.")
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
    raise consent.Configuration("Google credentials unavailable. Restore the original key or reconnect.")


def finish(item: Connection, session: UUID, ticket: str):
    flow = consent.consume(item, session, ticket)
    data = _tokens(item.provider, grant_type="authorization_code", code=flow.code,
                   redirect_uri=redirect(item.provider), code_verifier=flow.verifier)
    refresh = data.get("refresh_token")
    if not data.get("scope") or not isinstance(refresh, str) or not refresh:
        raise Unavailable("Offline access was not granted. Reconnect the account.")
    headers = {"Authorization": "Bearer " + data["access_token"]}
    if item.provider == "drive":
        profile = request("GET", DRIVE_API + "/about", headers=headers, params={"fields": "user(emailAddress)"}).get("user", {})
        email = profile.get("emailAddress")
    elif item.provider in ("calendar", "calendar_edit"):
        profile = request("GET", CALENDAR_API + "/users/me/calendarList/primary", headers=headers,
                          params={"fields": "id,primary"})
        email = profile.get("id") if profile.get("primary") is True else None
    else:
        email = request("GET", API + "/profile", headers=headers).get("emailAddress")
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
