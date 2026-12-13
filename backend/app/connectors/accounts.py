"""Hosted provider credentials, display fields and token revocation."""
from dataclasses import dataclass
from types import ModuleType

from app.connectors import consent, github_oauth, google_oauth, notion_oauth


@dataclass(frozen=True)
class Account:
    label: str
    oauth: ModuleType
    display: str = "email"
    token: str = "refresh"

    def revocation(self, item):
        try:
            return self.oauth.credentials(item)[self.token]
        except consent.Unavailable:
            return None


ACCOUNTS = {
    "gmail": Account("Gmail", google_oauth),
    "drive": Account("Drive", google_oauth),
    "calendar": Account("Calendar", google_oauth),
    "notion": Account("Notion", notion_oauth, "workspace", "access"),
    "github": Account("GitHub", github_oauth, "login", "access"),
}
