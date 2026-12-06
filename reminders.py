"""Astra Agent — reminder time parsing (v3.0).

Turns natural-language time phrases into a due timestamp:

  "in 30 minutes", "in 2 hours", "in 1 hour 15 minutes", "in 3 days",
  "at 7pm", "at 7:30 pm", "at 19:30", "tomorrow at 8am", "in 2 hours"
"""
import re
from datetime import datetime, timedelta

_NUM = r"(\d+(?:\.\d+)?)"

_UNIT_SECONDS = {
    "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1,
    "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60,
    "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
    "d": 86400, "day": 86400, "days": 86400,
    "w": 604800, "week": 604800, "weeks": 604800,
}

_IN_RE = re.compile(
    rf"in\s+{_NUM}\s*(second|sec|s|minute|min|mins|m|hour|hr|hrs|h|day|d|week|w)"
    rf"(?:\s*(?:and\s*)?{_NUM}\s*(second|sec|s|minute|min|mins|m|hour|hr|hrs|h|day|d|week|w))?",
    re.IGNORECASE)

_AT_RE = re.compile(
    r"\bat\s+" + _NUM + r"\s*(?::\s*" + _NUM + r")?\s*(am|pm|a\.m\.|p\.m\.)?",
    re.IGNORECASE)

_TOMORROW_RE = re.compile(r"\btomorrow\b", re.IGNORECASE)
_TODAY_RE = re.compile(r"\btoday\b", re.IGNORECASE)


def parse_due(text: str, now: datetime | None = None) -> float | None:
    """Return a unix timestamp for the first time phrase found, or None."""
    now = now or datetime.now()
    t = text.lower().strip()

    m = _IN_RE.search(t)
    if m:
        total = 0.0
        amount = float(m.group(1))
        total += amount * _UNIT_SECONDS.get(m.group(2).lower(), 60)
        if m.group(3) and m.group(4):
            total += float(m.group(3)) * _UNIT_SECONDS.get(m.group(4).lower(), 60)
        due = now + timedelta(seconds=total)
        return due.timestamp()

    # clock times ("at 7pm", "at 19:30", "tomorrow at 8am")
    at = _AT_RE.search(t)
    if at:
        hour = int(at.group(1))
        minute = int(at.group(2) or 0)
        ampm = (at.group(3) or "").replace(".", "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        base = now
        if _TOMORROW_RE.search(t):
            base = now + timedelta(days=1)
        elif not _TODAY_RE.search(t):
            # "at 7pm" with no day → today, unless that time already passed
            due_today = base.replace(hour=hour, minute=minute, second=0,
                                     microsecond=0)
            if due_today <= now:
                base = now + timedelta(days=1)
        due = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return due.timestamp()

    # bare day words
    if _TOMORROW_RE.search(t):
        return (now + timedelta(days=1)).replace(hour=9, minute=0, second=0,
                                                 microsecond=0).timestamp()
    return None


def human_due(due_ts: float, now: datetime | None = None) -> str:
    """'in 25 minutes' / 'tomorrow 09:00' style label."""
    if now is None:
        now = datetime.now()
    due = datetime.fromtimestamp(due_ts)
    # keep 'due' in the same timezone flavour as 'now' so they can subtract
    if now.tzinfo is not None and due.tzinfo is None:
        due = due.astimezone()
    elif now.tzinfo is None and due.tzinfo is not None:
        due = due.replace(tzinfo=None)
    delta = due - now
    secs = int(delta.total_seconds())
    if secs < 0:
        return "now"
    if secs < 90:
        return "in about a minute"
    if secs < 3600:
        return f"in {round(secs / 60)} minutes"
    if secs < 86400 and due.date() == now.date():
        return due.strftime("today at %I:%M %p")
    if due.date() == (now + timedelta(days=1)).date():
        return due.strftime("tomorrow at %I:%M %p")
    return due.strftime("on %d %b at %I:%M %p")
