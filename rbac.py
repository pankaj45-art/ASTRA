"""Astra Agent — Role-Based Access Control (RBAC) & Owner Protection.

Roles (strict hierarchy):
  owner : Permanent primary owner & super administrator. Unrestricted access.
          Cannot be deleted, demoted, or transferred.
  admin : Delegated administrator. Only has permissions explicitly granted by owner.
  pro   : Premium user with access to pro features & higher limits.
  free  : Standard user with access to permitted basic features.
"""
import json
from typing import Iterable

ROLES = ("owner", "admin", "pro", "free")

# Granular permissions that the owner can grant to an admin
ADMIN_PERMISSIONS = (
    "manage_users",
    "manage_subscriptions",
    "manage_models",
    "manage_providers",
    "manage_tools",
    "manage_config",
    "view_analytics",
    "view_logs",
    "manage_themes",
    "manage_features",
    "manage_db",
)

TIER_RANK = {
    "free": 0,
    "pro": 1,
    "admin": 2,
    "owner": 3,
}


def normalize_role(role: str | None) -> str:
    r = (role or "free").strip().lower()
    if r == "user":
        return "free"
    return r if r in ROLES else "free"


def parse_permissions(raw) -> list[str]:
    if isinstance(raw, list):
        return [str(p) for p in raw if p in ADMIN_PERMISSIONS]
    if isinstance(raw, str) and raw.strip():
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(p) for p in data if p in ADMIN_PERMISSIONS]
        except Exception:
            pass
    return []


def is_owner(user: dict | None) -> bool:
    return bool(user and normalize_role(user.get("role")) == "owner")


def is_admin_or_owner(user: dict | None) -> bool:
    return bool(user and normalize_role(user.get("role")) in ("owner", "admin"))


def has_permission(user: dict | None, perm: str) -> bool:
    if not user:
        return False
    role = normalize_role(user.get("role"))
    if role == "owner":
        return True
    if role == "admin":
        return perm in parse_permissions(user.get("permissions"))
    return False


def has_tier(user: dict | None, min_tier: str) -> bool:
    if not user:
        return False
    role = normalize_role(user.get("role"))
    return TIER_RANK.get(role, 0) >= TIER_RANK.get(normalize_role(min_tier), 0)


def sanitize_permissions(perms: Iterable[str]) -> list[str]:
    return [p for p in dict.fromkeys(str(x).strip() for x in perms) if p in ADMIN_PERMISSIONS]
