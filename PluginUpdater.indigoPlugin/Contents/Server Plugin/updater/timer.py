"""When the plugin's own timer should check for updates."""

import json
from datetime import UTC, datetime, timedelta

DEFAULT_INTERVAL_HOURS = 24


def interval_hours(value) -> int:
    """The check interval from plugin preferences, or a day if it's missing or not a positive whole number."""
    try:
        hours = int(value)
    except (TypeError, ValueError):
        return DEFAULT_INTERVAL_HOURS
    return hours if hours > 0 else DEFAULT_INTERVAL_HOURS


def check_due(last_checked: datetime | None, hours: int, now: datetime) -> bool:
    """
    Whether the timer should check now.

    A check is due when there's been none, when the interval has passed, or when the last check seems to be in the
    future, as after the clock is set back; otherwise a clock change could stop checks for a long time.
    """
    if last_checked is None or last_checked > now:
        return True
    return now - last_checked >= timedelta(hours=hours)


def last_checked_at(path: str) -> datetime | None:
    """When the saved check ran, from its checked_at time, or None if there's no usable saved check."""
    try:
        with open(path, encoding="utf-8") as f:
            checked_at = json.load(f).get("checked_at")
        when = datetime.fromisoformat(checked_at)
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)
