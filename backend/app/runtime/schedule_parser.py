from calendar import monthrange
from datetime import datetime, timedelta
import re
from typing import TypedDict


class ParsedSchedule(TypedDict, total=False):
    type: str  # "schedule" | "onetime"
    interval: int
    unit: str  # "hour" | "day" | "week" | "month"
    time: str  # "HH:mm"
    date: str  # "YYYY-MM-DD"


def parse_schedule_string(schedule_str: str | None) -> ParsedSchedule | None:
    """Parse the schedule format transmitted by the frontend workbench into structured parameters."""
    if not schedule_str:
        return None

    schedule_str = schedule_str.strip()

    # Recurring pattern: Every <interval> <unit>[s] at <HH:mm>
    # Examples: "Every 1 day at 09:00", "Every 2 hours at 14:30"
    recur_pattern = r"^Every\s+(?P<interval>\d{1,3})\s+(?P<unit>hour|day|week|month)s?\s+at\s+(?P<time>\d{1,2}:\d{2})$"
    m_recur = re.match(recur_pattern, schedule_str, re.IGNORECASE)
    if m_recur:
        return {
            "type": "schedule",
            "interval": int(m_recur.group("interval")),
            "unit": m_recur.group("unit").lower(),
            "time": m_recur.group("time"),
        }

    # One-time pattern: Once on <YYYY-MM-DD> at <HH:mm>
    # Example: "Once on 2026-09-05 at 09:00"
    onetime_pattern = r"^Once on\s+(?P<date>\d{4}-\d{2}-\d{2})\s+at\s+(?P<time>\d{1,2}:\d{2})$"
    m_one = re.match(onetime_pattern, schedule_str, re.IGNORECASE)
    if m_one:
        return {
            "type": "onetime",
            "date": m_one.group("date"),
            "time": m_one.group("time"),
        }

    return None


def first_run(trigger: str, schedule: str | None, now: datetime) -> datetime | None:
    """Calculate the first occurrence. All persisted schedule clocks are naive UTC."""
    if trigger == "manual":
        return None
    spec = parse_schedule_string(schedule)
    if not spec or spec["type"] != trigger:
        raise ValueError("Provide a schedule matching the selected trigger")
    clock = datetime.strptime(spec["time"], "%H:%M").time()
    if trigger == "onetime":
        due = datetime.combine(datetime.strptime(spec["date"], "%Y-%m-%d"), clock)
        if due <= now:
            raise ValueError("Choose a future date and time in UTC")
        return due
    if not 1 <= spec["interval"] <= 365:
        raise ValueError("Schedule interval must be between 1 and 365")
    due = datetime.combine(now, clock)
    return due if due > now else due + timedelta(days=1)


def following_run(schedule: str, due: datetime, now: datetime) -> datetime | None:
    """Coalesce missed occurrences into one dispatch, retaining the scheduled clock."""
    spec = parse_schedule_string(schedule)
    if not spec:
        raise ValueError("Invalid schedule")
    if spec["type"] == "onetime":
        return None
    count = spec["interval"]
    unit = spec["unit"]
    if unit != "month":
        step = timedelta(**{unit + "s": count})
        return due + step * ((now - due) // step + 1)

    # Clamp to the last valid day of a shorter month.
    candidate = due
    while candidate <= now:
        year, month = divmod(candidate.year * 12 + candidate.month - 1 + count, 12)
        day = min(candidate.day, monthrange(year, month + 1)[1])
        candidate = candidate.replace(year=year, month=month + 1, day=day)
    return candidate
