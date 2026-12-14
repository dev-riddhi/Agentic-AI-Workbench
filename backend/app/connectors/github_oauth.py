"""GitHub App user authorization, expiring credentials and fixed HTTPS endpoints."""
from base64 import urlsafe_b64encode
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
from app.connectors.consent import Unavailable
from database.models import Connection

API = "https://api.github.com"
LOGIN = "https://github.com/login/oauth"
VERSION = "2026-03-10"


class Unauthorized(consent.Reauthorize):
    pass


def config(provider="github"):
    try:
        client = os.environ["WORKBENCH_GITHUB_CLIENT_ID"].strip()
        secret = os.environ["WORKBENCH_GITHUB_CLIENT_SECRET"].strip()
        if provider == "github" and re.fullmatch(r"[A-Za-z0-9._-]{3,128}", client) and secret:
            return client, secret, Fernet(os.environ["WORKBENCH_GITHUB_TOKEN_KEY"].encode())
    except (KeyError, ValueError):
        pass
    raise consent.Configuration("GitHub App access is not configured on this host.")


def request(method, path, *, token=None, **kwargs):
    if network.local_only():
        raise consent.Unavailable(network.BLOCKED)
    exchange = path == "/access_token"
    url = (LOGIN if exchange else API) + path
    headers = {"Accept": "application/json" if exchange else "application/vnd.github+json"}
    if not exchange and path != "/graphql":
        headers["X-GitHub-Api-Version"] = VERSION
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with httpx.stream(method, url, headers=headers, timeout=5, follow_redirects=False,
                          trust_env=False, **kwargs) as response:
            status = response.status_code
            if status == 401:
                raise Unauthorized("GitHub authorization expired. Reconnect the account.")
            if status == 429 or status == 403 and (
                response.headers.get("X-RateLimit-Remaining") == "0" or "Retry-After" in response.headers
            ):
                raise Unavailable("GitHub rate limit reached. Try again later.")
            if status == 403:
                raise consent.Denied("GitHub denied access. Review the app installation.")
            if status == 404:
                raise consent.Missing("GitHub resource unavailable.")
            if method == "DELETE" and status == 204:
                return {}
            if status != 200:
                raise Unavailable("GitHub request failed. Try again later.")
            raw = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                raw.extend(chunk)
                if len(raw) > 2_000_000:
                    raise Unavailable("GitHub response too large. Select fewer repositories.")
            result = json.loads(raw)
            if isinstance(result, dict):
                if exchange and result.get("error"):
                    raise consent.Reauthorize("GitHub authorization failed. Reconnect the account.")
                if result.get("errors"):
                    raise Unavailable("GitHub could not complete the query. Check permissions or retry later.")
                return result
    except (httpx.HTTPError, ValueError, RecursionError):
        pass
    raise Unavailable("GitHub did not respond as expected.")


def start(owner: UUID, session: UUID, provider: str):
    if network.local_only():
        raise consent.Unavailable(network.BLOCKED)
    client, _, _ = config(provider)
    verifier = secrets.token_urlsafe(48)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = consent.begin(owner, session, provider, verifier)
    return LOGIN + "/authorize?" + urlencode(dict(
        client_id=client, redirect_uri=consent.redirect(provider), scope="offline_access",
        state=state, code_challenge=challenge, code_challenge_method="S256",
    ))


def _exchange(item: Connection, previous=None, **params):
    client, secret, key = config(item.provider)
    pair = request("POST", "/access_token", data=dict(client_id=client, client_secret=secret, **params))
    access, refresh = pair.get("access_token"), pair.get("refresh_token")
    if (not isinstance(access, str) or not access.startswith("ghu_") or pair.get("scope")
            or not isinstance(refresh, str) or not refresh.startswith("ghr_")):
        raise consent.Reauthorize("Use a GitHub App with expiring user tokens.")
    user = request("GET", "/user", token=access)
    login, uid = user.get("login"), user.get("id")
    if (not isinstance(login, str) or not login or type(uid) is not int or uid <= 0
            or previous and previous["uid"] != uid):
        raise consent.Reauthorize("Could not verify GitHub account. Reconnect.")
    data = dict(provider="github", owner=str(item.owner_id), connection=str(item.id), client=client,
                login=login[:100], uid=uid, access=access, refresh=refresh)
    item.encrypted_credentials = key.encrypt(json.dumps(data).encode()).decode()
    return access


def credentials(item: Connection) -> dict:
    client, _, key = config(item.provider)
    try:
        data = json.loads(key.decrypt(item.encrypted_credentials or ""))
        if (data["provider"] == "github" and data["client"] == client and data["owner"] == str(item.owner_id)
                and data["connection"] == str(item.id) and data["uid"] and data["login"]
                and data["access"] and data["refresh"]):
            return data
    except (InvalidToken, ValueError, KeyError, TypeError):
        pass
    raise consent.Configuration("GitHub credentials unavailable. Restore the original key or reconnect.")


def finish(item: Connection, session: UUID, ticket: str):
    flow = consent.consume(item, session, ticket)
    _exchange(item, code=flow.code, code_verifier=flow.verifier, redirect_uri=consent.redirect(item.provider))


def _renew(item, data):
    return _exchange(item, previous=data, grant_type="refresh_token", refresh_token=data["refresh"])


def rotate(db, item, rejected):
    return consent.rotate(db, item, rejected, credentials=credentials, renew=_renew, revoke=revoke)


def revoke(token):
    client, secret, _ = config()
    request("DELETE", f"/applications/{client}/token", auth=(client, secret), json={"access_token": token})
