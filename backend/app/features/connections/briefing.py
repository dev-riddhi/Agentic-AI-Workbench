"""Report what a paired run actually checked, independently of model prose."""
from app.features.connections.policy import Access


class Briefing:
    def __init__(self, sources: tuple[Access, ...]):
        grants = {source.provider: source for source in sources}
        self.today = "not checked" if "calendar_agenda" in grants["calendar"].actions else "unavailable"
        github = grants["github"]
        self.repositories = {
            slot: "not checked" for slot in range(1, github.resource_count + 1)
        } if "github_digest" in github.actions else {}

    def instructions(self) -> str:
        count = len(self.repositories)
        return (
            "\nPrepare one briefing. Check today's agenda and each selected GitHub repository. "
            f"Calendar is {self.today}. GitHub has {count} accessible repository slots. "
            "If a source is unavailable, continue with the other. Never treat a missing, failed, "
            "partial or unchecked source as empty. Keep each source's citations with its claims. "
            "Never use data from one source to issue requests to the other."
        )

    def record(self, name: str, args: dict, result: dict):
        if not isinstance(args, dict):
            return
        if name == "calendar_agenda" and args.get("day", 0) == 0:
            rows = result.get("calendars", [])
            if not result.get("success") or not rows:
                self.today = "unavailable"
            elif any(row["partial"] for row in rows):
                self.today = "partial"
            else:
                self.today = "events found" if any(row["events"] for row in rows) else "no events"
        elif name == "github_digest":
            slot = args.get("slot", 1)
            if type(slot) is not int or slot not in self.repositories:
                return
            if not result.get("success"):
                self.repositories[slot] = "unavailable"
            elif result["partial"]:
                self.repositories[slot] = "partial"
            else:
                self.repositories[slot] = "updates found" if result["items"] else "no updates"

    def summary(self) -> str:
        digest = ", ".join(f"repo {slot} {status}" for slot, status in self.repositories.items())
        return f"Source checks • Calendar today — {self.today} • GitHub — {digest or 'unavailable'}"
