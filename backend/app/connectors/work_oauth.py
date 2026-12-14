"""Delegated read-only accounts for Slack, Jira Cloud and Microsoft 365."""
from contextlib import contextmanager
from base64 import urlsafe_b64encode
from hashlib import sha256
import json
import os
import re
import secrets
from time import monotonic
from urllib.parse import urlencode, urlsplit

from cryptography.fernet import Fernet, InvalidToken
import httpx

from app import network
from app.connectors import consent
from app.connectors.consent import Unavailable

GRAPH = "https://graph.microsoft.com/v1.0"
SLACK = "https://slack.com/api"
ATLASSIAN = "https://api.atlassian.com"
LOGIN = "https://login.microsoftonline.com/organizations/oauth2/v2.0"
LABELS = {"slack": "Slack", "jira": "Jira", "onedrive": "OneDrive", "onenote": "OneNote", "teams": "Teams"}
SCOPES = {
    "slack": "channels:read,channels:history",
    "jira": "read:jira-work offline_access",
    "onedrive": "User.Read Files.Read offline_access",
    "onenote": "User.Read Notes.Read offline_access",
    "teams": "User.Read Channel.ReadBasic.All ChannelMessage.Read.All offline_access",
}
SITE = r"https://[a-z0-9][a-z0-9-]*\.atlassian\.net"
WORKSPACE = r"https://[a-z0-9][a-z0-9-]*\.slack\.com"


def config(provider):
    prefix = "WORKBENCH_" + provider.upper() + "_"
    try:
        client = os.environ[prefix + "CLIENT_ID"].strip()
        secret = os.environ[prefix + "CLIENT_SECRET"].strip()
        key = Fernet(os.environ[prefix + "TOKEN_KEY"].encode())
        redirect = os.getenv(prefix + "REDIRECT_URI", consent.redirect(provider).replace("127.0.0.1", "localhost"))
        url = urlsplit(redirect)
        if (provider not in SCOPES or not client or not secret or not url.hostname or url.username
                or url.query or url.fragment or url.path != f"/api/v1/connections/{provider}/callback"):
            raise ValueError
        if url.scheme != "https" and not (
                provider != "slack" and url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")):
            raise ValueError
        if provider == "jira" and not re.fullmatch(SITE, os.getenv(prefix + "SITE", "")):
            raise ValueError
        return client, secret, key, redirect
    except (KeyError, ValueError):
        raise consent.Configuration("Check the provider client, callback and encryption key on this host.") from None


@contextmanager
def stream(method, url, headers, timeout, **kwargs):
    # Use the transport directly so httpx never logs preauthenticated download URLs.
    # The transport makes a single request, with no automatic redirects or cookies.
    req = httpx.Request(method, url, headers=headers, **kwargs,
                        extensions={"timeout": httpx.Timeout(timeout).as_dict()})
    with httpx.HTTPTransport(trust_env=False) as transport:
        response = transport.handle_request(req)
        try:
            yield response
        finally:
            response.close()


def request(method, url, *, token=None, kind="json", limit=512_000, timeout=6, **kwargs):
    """Only the provider adapters construct URLs. Never forward bearer tokens on redirects."""
    if network.local_only():
        raise Unavailable(network.BLOCKED)
    headers = {"Accept-Encoding": "identity"}
    if token:
        headers["Authorization"] = "Bearer " + token
    start_time = monotonic()
    try:
        with stream(method, url, headers, timeout, **kwargs) as response:
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise Unavailable("Expected an uncompressed response.")
            status = response.status_code
            if status == 401:
                raise consent.Reauthorize("Authorization expired. Reconnect this account.")
            if status == 403:
                raise consent.Denied("Access denied. Check provider permissions.")
            if status == 404:
                raise consent.Missing("Selected resource is unavailable.")
            if status == 429:
                raise Unavailable("Provider rate limit reached. Try again later.")
            if status == 302 and kind == "location":
                return response.headers.get("location", "")
            if status == 400 and method == "POST":
                raise consent.Reauthorize("Authorization failed. Check consent and reconnect.")
            if status != 200:
                raise Unavailable("Provider request failed. Try again later.")
            raw = bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw) > limit or monotonic() - start_time > timeout:
                    raise Unavailable("Provider response exceeded the size or time limit.")
            if kind == "text":
                return raw.decode("utf-8-sig")
            result = json.loads(raw)
            if isinstance(result, list) and url == ATLASSIAN + "/oauth/token/accessible-resources":
                return result
            if isinstance(result, dict):
                if url.startswith(SLACK + "/") and result.get("ok") is not True:
                    code = result.get("error")
                    if code in ("invalid_auth", "token_expired", "token_revoked", "account_inactive"):
                        raise consent.Reauthorize("Slack authorization expired.")
                    if code == "channel_not_found":
                        raise consent.Missing("Slack channel unavailable.")
                    if code in ("missing_scope", "not_in_channel"):
                        raise consent.Denied("Slack denied channel access.")
                    raise Unavailable("Slack request failed. Review access and try later.")
                return result
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError):
        pass
    raise Unavailable("Could not read the provider response.")


def start(owner, session, provider):
    if network.local_only():
        raise Unavailable(network.BLOCKED)
    client, _, _, redirect = config(provider)
    params = dict(client_id=client, redirect_uri=redirect)
    verifier = ""
    if provider == "slack":
        url = "https://slack.com/oauth/v2/authorize"
        params.update(user_scope=SCOPES[provider])
    elif provider == "jira":
        url = "https://auth.atlassian.com/authorize"
        params.update(audience="api.atlassian.com", prompt="consent", response_type="code", scope=SCOPES[provider])
    else:
        url = LOGIN + "/authorize"
        verifier = secrets.token_urlsafe(48)
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
        params.update(response_type="code", scope=SCOPES[provider], code_challenge=challenge,
                      code_challenge_method="S256", prompt="select_account")
    params["state"] = consent.begin(owner, session, provider, verifier)
    return url + "?" + urlencode(params)


def identity(provider, access):
    if provider == "jira":
        site = os.environ["WORKBENCH_JIRA_SITE"]
        sites = request("GET", ATLASSIAN + "/oauth/token/accessible-resources", token=access)
        for row in sites:
            if (isinstance(row, dict) and row.get("url") == site and row.get("scopes") == ["read:jira-work"]
                    and isinstance(row.get("id"), str)
                    and re.fullmatch(r"[a-zA-Z0-9-]{1,128}", str(row.get("id", "")))):
                return row["id"], site.removeprefix("https://"), site
        raise consent.Denied("Choose the configured Jira site and approve read access.")
    if provider == "slack":
        data = request("POST", SLACK + "/auth.test", token=access)
        base = str(data.get("url", "")).rstrip("/")
        if not re.fullmatch(WORKSPACE, base) or not all(
                isinstance(data.get(key), str) and data[key] for key in ("team_id", "user_id")):
            raise consent.Denied("Could not verify the Slack workspace.")
        return data["team_id"] + "/" + data["user_id"], base.removeprefix("https://"), base
    data = request("GET", GRAPH + "/me", token=access, params={"$select": "id,userPrincipalName"})
    if not all(isinstance(data.get(key), str) and data[key] for key in ("id", "userPrincipalName")):
        raise consent.Denied("Could not verify the Microsoft account.")
    return data["id"], data["userPrincipalName"], GRAPH


def exchange(item, previous=None, **params):
    provider = item.provider
    client, secret, key, _ = config(provider)
    params.update(client_id=client, client_secret=secret)
    if provider == "slack":
        response = request("POST", SLACK + "/oauth.v2.access", data=params)
        pair = response.get("authed_user", response if previous else None)
        if not isinstance(pair, dict) or pair.get("token_type") != "user":
            raise consent.Denied("Authorize a Slack user account.")
    elif provider == "jira":
        pair = request("POST", "https://auth.atlassian.com/oauth/token", json=params)
    else:
        pair = request("POST", LOGIN + "/token", data=dict(params, scope=SCOPES[provider]))
    access, refresh = pair.get("access_token"), pair.get("refresh_token")
    if (not isinstance(access, str) or not access or (refresh is not None and not isinstance(refresh, str))
            or (provider != "slack" and not refresh)):
        raise consent.Reauthorize("Reconnect the account and approve offline access.")
    scopes = pair.get("scope")
    if provider != "jira" or scopes:
        expected = set(SCOPES[provider].replace(",", " ").lower().split()) - {"offline_access"}
        received = {s.removeprefix("https://graph.microsoft.com/").lower()
                    for s in str(scopes).replace(",", " ").split()}
        if received - {"offline_access", "openid", "profile", "email"} != expected:
            raise consent.Denied("Review the app permissions. Use a dedicated read-only registration.")
    uid, name, base = identity(provider, access)
    if previous and uid != previous["uid"]:
        raise consent.Reauthorize("Provider identity changed. Reconnect.")
    data = dict(owner=str(item.owner_id), connection=str(item.id), provider=provider,
                client=client, uid=uid, login=name[:160], base=base, access=access, refresh=refresh)
    item.encrypted_credentials = key.encrypt(json.dumps(data).encode()).decode()
    return access


def credentials(item):
    client, _, key, _ = config(item.provider)
    try:
        data = json.loads(key.decrypt(item.encrypted_credentials or ""))
        if (data["owner"] == str(item.owner_id) and data["connection"] == str(item.id)
                and data["client"] == client and data["provider"] == item.provider
                and data["uid"] and data["access"] and data["login"]
                and (item.provider != "jira" or data["base"] == os.getenv("WORKBENCH_JIRA_SITE"))):
            return data
    except (InvalidToken, KeyError, TypeError, ValueError):
        pass
    raise consent.Configuration("Restore the original key and provider settings or reconnect.")


def finish(item, session, ticket):
    flow = consent.consume(item, session, ticket)
    params = dict(code=flow.code, redirect_uri=config(item.provider)[3])
    if item.provider != "slack":
        params["grant_type"] = "authorization_code"
    if flow.verifier:
        params["code_verifier"] = flow.verifier
    exchange(item, **params)


def revoke(token):
    # Only Slack has a per-token revocation call in these adapters.
    if not request("POST", SLACK + "/auth.revoke", token=token).get("revoked"):
        raise Unavailable("Review app access in Slack.")


def rotate(db, item, rejected):
    def renew(current, data):
        if not data["refresh"]:
            raise consent.Reauthorize("Reconnect to restore read access.")
        return exchange(current, previous=data, grant_type="refresh_token", refresh_token=data["refresh"])

    return consent.rotate(db, item, rejected, credentials=credentials, renew=renew,
                          revoke=revoke if item.provider == "slack" else lambda _: None)
