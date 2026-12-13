"""Provider-bound, one-use consent handoffs for the single-process workbench."""
from dataclasses import dataclass, replace
import secrets
from threading import Lock
import time
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from database.models import Connection


class Unavailable(Exception):
    """Only static provider errors may cross the API."""


class Configuration(Unavailable):
    """Host setup or encrypted credentials need attention."""


class Denied(Unavailable):
    """The provider refused a request without confirming the resource is gone."""


class Reauthorize(Unavailable):
    """The provider rejected account authorization."""


class Missing(Unavailable):
    """A resource can no longer be listed or read."""


def redirect(provider: str) -> str:
    return f"http://127.0.0.1:8000/api/v1/connections/{provider}/callback"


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


def begin(owner: UUID, session: UUID, provider: str, verifier: str = "") -> str:
    state = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _lock:
        for key, flow in list(_pending.items()):
            if flow.expires <= now or (flow.session == session and flow.provider == provider):
                del _pending[key]
        if len(_pending) >= 128:
            raise Unavailable("Too many pending connections. Try later.")
        _pending[state] = Consent(owner, session, verifier, now + 600, provider)
    return state


def callback(state: str, code: str, provider: str) -> str:
    """Hand off only a random ticket. A valid Workbench session must still complete consent."""
    with _lock:
        flow = _pending.pop(state, None)
        if not flow or flow.provider != provider or flow.code or flow.expires <= time.monotonic() or not 0 < len(code) <= 4096:
            return "denied"
        ticket = secrets.token_urlsafe(32)
        _pending[ticket] = replace(flow, code=code)
        return ticket


def consume(item: Connection, session: UUID, ticket: str) -> Consent:
    with _lock:
        flow = _pending.pop(ticket, None)
    if (not flow or not flow.code or flow.expires <= time.monotonic()
            or flow.provider != item.provider or flow.owner != item.owner_id or flow.session != session):
        raise Unavailable("Consent expired or session changed. Start again.")
    return flow


_refresh_lock = Lock()


def rotate(db: Session, item: Connection, rejected: str, *, credentials, renew, revoke) -> str:
    # Persist the new token pair independently of the caller's grant and run.
    # A concurrent request in this process may already have renewed the pair.
    with _refresh_lock, Session(db.get_bind()) as renewal:
        current = renewal.get(Connection, item.id)
        if current is None:
            raise Unavailable("Account disconnected.")
        data = credentials(current)
        if data["access"] != rejected:
            return data["access"]
        access = renew(current, data)
        try:
            renewal.commit()
        except StaleDataError:
            # Disconnect removed this account while the provider issued a new pair.
            renewal.rollback()
            try:
                revoke(access)
            except Unavailable:
                pass
            raise Unavailable("Account disconnected.") from None
        return access
