"""Astra Agent — safe timezone helpers (v3.3.1).

Windows Python has NO built-in world-clock data: ZoneInfo('Asia/Kolkata')
raises unless the optional 'tzdata' package is installed. That crash took
Astra down at startup on Windows (TZDATA-FIX). These helpers fall back to
fixed-offset timezones so Astra always works everywhere.
"""
import datetime

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), name="IST")

_FALLBACKS = {
    "asia/kolkata": IST,
    "asia/calcutta": IST,
    "kolkata": IST,
    "india": IST,
    "utc": datetime.timezone.utc,
    "gmt": datetime.timezone(datetime.timedelta(0), name="GMT"),
    "london": datetime.timezone(datetime.timedelta(0), name="GMT"),
    "new york": datetime.timezone(datetime.timedelta(hours=-5), name="ET"),
    "america/new_york": datetime.timezone(datetime.timedelta(hours=-5), name="ET"),
    "dubai": datetime.timezone(datetime.timedelta(hours=4), name="GST"),
    "singapore": datetime.timezone(datetime.timedelta(hours=8), name="SGT"),
}


def kolkata_tz() -> datetime.tzinfo:
    """India time (Asia/Kolkata), with a fixed +05:30 fallback."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("Asia/Kolkata")
    except Exception:  # noqa: BLE001 — Windows without tzdata
        return IST


def resolve_tz(name: str) -> datetime.tzinfo | None:
    """Resolve any IANA timezone name safely; None if unknown/unsupported."""
    key = name.strip().lower()
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001 — no tzdata / bad name
        return _FALLBACKS.get(key)
