"""Astra Agent — authentication helpers (stdlib only, no extra dependencies).

Passwords: PBKDF2-HMAC-SHA256 with a per-user random salt (200k iterations).
Sessions: opaque random tokens; only their SHA-256 digest is stored.
"""
import hashlib
import hmac
import secrets

_PBKDF2_ROUNDS = 200_000
TOKEN_BYTES = 32


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), _PBKDF2_ROUNDS
    ).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), _PBKDF2_ROUNDS
    ).hex()
    return hmac.compare_digest(candidate, digest)


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()
