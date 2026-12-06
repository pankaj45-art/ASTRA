"""Astra Agent — content safety filter.

A lightweight, zero-cost moderation layer for public deployments:
- word-boundary matching against a built-in blocklist (severe profanity,
  slurs, self-harm and violence instructions)
- the blocklist is extensible via config.json (public.safety.blocklist)
- checks run on user input (chat, goals, memories) BEFORE it reaches the model

Honest limits: this is a keyword filter, not a semantic classifier. For a
large public launch, pair it with a real moderation model (see
DEPLOYMENT_GUIDE.md → Moderation). It stops the obvious stuff cheaply.
"""
import logging
import re

log = logging.getLogger("astra.safety")

# Severe terms only — chosen to catch clear abuse without false positives on
# everyday language. Editable via config.json → public.safety.blocklist.
DEFAULT_BLOCKLIST = [
    "fuck", "fucking", "fucked", "motherfucker", "shit", "bullshit",
    "bitch", "bastard", "asshole", "dickhead", "cunt", "prick",
    "slut", "whore", "faggot", "nigger", "nigga", "chink", "kike",
    "spic", "retard", "retarded", "tranny",
    "kill yourself", "kys", "how to make a bomb", "bomb instructions",
    "child porn", "child pornography",
]

_MAX_LEN = 20_000  # refuse absurdly long inputs


def _patterns(blocklist: list[str]) -> list[re.Pattern]:
    out = []
    for term in blocklist:
        t = term.strip().lower()
        if not t:
            continue
        out.append(re.compile(r"\b" + re.escape(t) + r"\b", re.IGNORECASE))
    return out


def check_text(text: str, cfg: dict) -> tuple:
    """Returns (ok: bool, reason: str). ok=True means the text is allowed."""
    pub = cfg.get("public", {}) or {}
    safety = pub.get("safety", {}) or {}
    if not safety.get("enabled", True):
        return True, ""

    text = text or ""
    if len(text) > _MAX_LEN:
        return False, "message is too long"

    blocklist = list(DEFAULT_BLOCKLIST) + list(safety.get("blocklist", []) or [])
    for pattern in _patterns(blocklist):
        if pattern.search(text):
            return False, "message contains prohibited content"
    return True, ""


def blocked(text: str, cfg: dict) -> bool:
    ok, _reason = check_text(text, cfg)
    return not ok
