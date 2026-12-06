"""Astra Agent — Permanent Owner & Super-Administrator API.

Provides unrestricted platform control for the permanent `owner` account,
plus delegated endpoints for `admin` users with explicit owner-granted
permissions.
"""
import json
import os
import secrets
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from . import auth as auth_mod
from . import config as cfg_mod
from . import rbac

router = APIRouter(tags=["owner"])


def _get_ctx():
    from .main import _cfg, db
    return db, _cfg


def require_user_dep(authorization: str = Header(default="")) -> dict:
    db, _ = _get_ctx()
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "login required")
    user = db.get_user_by_token(auth_mod.token_digest(authorization[7:]))
    if user is None:
        raise HTTPException(401, "invalid or expired session")
    if user.get("is_active", 1) == 0:
        raise HTTPException(403, "account is disabled")
    u = dict(user)
    u["role"] = rbac.normalize_role(u.get("role"))
    u["permissions_list"] = rbac.parse_permissions(u.get("permissions"))
    return u


def require_owner(user: dict = Depends(require_user_dep)) -> dict:
    if not rbac.is_owner(user):
        raise HTTPException(403, "permanent owner privileges required")
    return user


def require_perm(perm: str):
    def _dep(user: dict = Depends(require_user_dep)) -> dict:
        if not rbac.has_permission(user, perm):
            raise HTTPException(403, f"missing permission: {perm}")
        return user
    return _dep


# ---------------- schemas ----------------
class OwnerUserCreate(BaseModel):
    username: str
    password: str
    role: str = "free"
    permissions: list[str] = []


class OwnerUserUpdate(BaseModel):
    role: Optional[str] = None
    permissions: Optional[list[str]] = None
    is_active: Optional[bool] = None


class FeatureUpdate(BaseModel):
    enabled: Optional[bool] = None
    tier_min: Optional[str] = None


class OwnerRecoverRequest(BaseModel):
    recovery_key: str
    new_password: str


class ThemeConfigRequest(BaseModel):
    default_wallpaper: Optional[str] = None
    default_theme: Optional[str] = None
    animation_intensity: Optional[float] = None


class ProviderConfigRequest(BaseModel):
    id: str
    name: str
    kind: str = "openai_compat"
    base_url: str = ""
    api_key_env: str = ""
    api_key: str = ""
    default_model: str = ""
    enabled: bool = True
    priority: int = 20
    cost_tier: str = "medium"


# ---------------- owner recovery ----------------
@router.post("/api/auth/owner-recover")
async def owner_recover(req: OwnerRecoverRequest, request: Request):
    """Secure owner recovery using either the generated recovery key or
    the server-side ASTRA_OWNER_RECOVERY_KEY environment variable."""
    db, _ = _get_ctx()
    owner = db.get_owner_user()
    if not owner:
        raise HTTPException(404, "no owner account exists")
    if len(req.new_password or "") < 6:
        raise HTTPException(400, "password must be at least 6 characters")

    key = (req.recovery_key or "").strip()
    if not key:
        raise HTTPException(400, "recovery_key is required")

    env_key = os.environ.get("ASTRA_OWNER_RECOVERY_KEY", "").strip()
    stored_hash = (owner.get("recovery_hash") or "").strip()

    ok = False
    if env_key and secrets.compare_digest(key, env_key):
        ok = True
    elif stored_hash and auth_mod.verify_password(key, stored_hash):
        ok = True

    if not ok:
        db.add_audit_log(
            owner["username"], "owner_recover_failed", owner["username"],
            "invalid recovery key", request.client.host if request.client else "",
        )
        raise HTTPException(403, "invalid recovery key")

    db.reset_user_password(owner["username"], auth_mod.hash_password(req.new_password))
    db.add_audit_log(
        owner["username"], "owner_recover_success", owner["username"],
        "password reset via recovery key", request.client.host if request.client else "",
    )
    return {"ok": True, "username": owner["username"], "message": "owner password reset; please log in"}


@router.post("/api/owner/recovery-key")
async def generate_owner_recovery_key(user: dict = Depends(require_owner)):
    """Generate a one-time recovery key for the permanent owner account."""
    db, _ = _get_ctx()
    raw_key = "ASTRA-OWN-" + secrets.token_urlsafe(18)
    db.set_owner_recovery_hash(user["id"], auth_mod.hash_password(raw_key))
    db.add_audit_log(user["username"], "owner_recovery_key_rotated", user["username"])
    return {
        "ok": True,
        "recovery_key": raw_key,
        "note": "Save this key securely offline. It will not be shown again.",
    }


# ---------------- overview & analytics ----------------
@router.get("/api/owner/overview")
async def owner_overview(user: dict = Depends(require_perm("view_analytics"))):
    db, cfg = _get_ctx()
    stats = db.admin_stats()
    usage = db.usage_summary(hours=24)
    flags = db.list_feature_flags()
    providers = db.list_provider_configs()
    for p in providers:
        p["has_key"] = bool(p.get("api_key_enc") or os.environ.get(p.get("api_key_env") or "", "").strip())
        p.pop("api_key_enc", None)
    db_path = cfg_mod.resolve_path(cfg, "db_path")
    db_size = db_path.stat().st_size if db_path.exists() else 0
    return {
        "owner": user["username"],
        "is_owner": rbac.is_owner(user),
        "version": cfg_mod.VERSION,
        "stats": stats,
        "usage_24h": usage,
        "feature_flags": flags,
        "providers": providers,
        "db_size_bytes": db_size,
        "available_permissions": list(rbac.ADMIN_PERMISSIONS),
        "roles": list(rbac.ROLES),
    }


@router.get("/api/owner/analytics")
async def owner_analytics(hours: int = 24, user: dict = Depends(require_perm("view_analytics"))):
    db, _ = _get_ctx()
    return db.usage_summary(hours=max(1, min(720, int(hours))))


# ---------------- user & subscription management ----------------
@router.get("/api/owner/users")
async def owner_list_users(user: dict = Depends(require_perm("manage_users"))):
    db, _ = _get_ctx()
    users = db.list_users()
    for u in users:
        u.pop("recovery_hash", None)
        u["role"] = rbac.normalize_role(u.get("role"))
        u["permissions"] = rbac.parse_permissions(u.get("permissions"))
        u["is_active"] = bool(u.get("is_active", 1))
    return {"users": users, "available_permissions": list(rbac.ADMIN_PERMISSIONS)}


@router.post("/api/owner/users")
async def owner_create_user(req: OwnerUserCreate, user: dict = Depends(require_perm("manage_users"))):
    db, _ = _get_ctx()
    uname = (req.username or "").strip()
    if len(uname) < 2 or len(uname) > 32:
        raise HTTPException(400, "username must be 2-32 chars")
    if len(req.password or "") < 6:
        raise HTTPException(400, "password must be at least 6 characters")
    role = rbac.normalize_role(req.role)
    if role == "owner":
        raise HTTPException(403, "cannot create another owner account")
    perms = rbac.sanitize_permissions(req.permissions) if role == "admin" else []
    if role == "admin" and not rbac.is_owner(user):
        raise HTTPException(403, "only the permanent owner can create admin accounts")
    try:
        uid = db.create_user(uname, auth_mod.hash_password(req.password), role=role)
        if perms:
            db.update_user_access(uid, permissions_json=json.dumps(perms))
    except Exception:
        raise HTTPException(409, "username already exists")
    db.add_audit_log(user["username"], "user_create", uname, f"role={role}")
    return {"id": uid, "username": uname, "role": role, "permissions": perms}


@router.patch("/api/owner/users/{user_id}")
async def owner_update_user(user_id: int, req: OwnerUserUpdate,
                            user: dict = Depends(require_perm("manage_users"))):
    db, _ = _get_ctx()
    target = db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(404, "user not found")
    if rbac.normalize_role(target.get("role")) == "owner":
        raise HTTPException(403, "permanent owner account cannot be modified or demoted")

    new_role = rbac.normalize_role(req.role) if req.role is not None else None
    if new_role == "owner":
        raise HTTPException(403, "ownership cannot be transferred or granted")
    if (new_role == "admin" or req.permissions is not None) and not rbac.is_owner(user):
        raise HTTPException(403, "only the permanent owner can grant admin roles or permissions")

    perms_json = None
    if req.permissions is not None:
        perms_json = json.dumps(rbac.sanitize_permissions(req.permissions))

    try:
        updated = db.update_user_access(
            user_id,
            role=new_role,
            permissions_json=perms_json,
            is_active=(1 if req.is_active else 0) if req.is_active is not None else None,
        )
    except ValueError as e:
        raise HTTPException(403, str(e))
    db.add_audit_log(user["username"], "user_update", target["username"],
                     f"role={new_role} active={req.is_active}")
    return {"ok": True, "user": updated}


@router.delete("/api/owner/users/{user_id}")
async def owner_delete_user(user_id: int, user: dict = Depends(require_perm("manage_users"))):
    db, _ = _get_ctx()
    target = db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(404, "user not found")
    if rbac.normalize_role(target.get("role")) == "owner":
        raise HTTPException(403, "permanent owner account cannot be deleted")
    if user_id == user["id"]:
        raise HTTPException(400, "cannot delete your own account here")
    try:
        db.delete_user(user_id)
    except ValueError as e:
        raise HTTPException(403, str(e))
    db.add_audit_log(user["username"], "user_delete", target["username"])
    return {"ok": True}


# ---------------- feature flags ----------------
@router.get("/api/owner/features")
async def owner_list_features(user: dict = Depends(require_user_dep)):
    db, _ = _get_ctx()
    return {"features": db.list_feature_flags()}


@router.patch("/api/owner/features/{key}")
async def owner_update_feature(key: str, req: FeatureUpdate,
                               user: dict = Depends(require_perm("manage_features"))):
    db, _ = _get_ctx()
    tier = rbac.normalize_role(req.tier_min) if req.tier_min is not None else None
    if tier == "owner":
        tier = "admin"
    updated = db.set_feature_flag(key, enabled=req.enabled, tier_min=tier)
    if not updated:
        raise HTTPException(404, "feature flag not found")
    db.add_audit_log(user["username"], "feature_update", key,
                     f"enabled={req.enabled} tier_min={tier}")
    return {"ok": True, "feature": updated}


# ---------------- audit & system logs ----------------
@router.get("/api/owner/audit-logs")
async def owner_audit_logs(limit: int = 100, user: dict = Depends(require_perm("view_logs"))):
    db, _ = _get_ctx()
    return {"logs": db.list_audit_logs(limit=limit)}


@router.get("/api/owner/system-logs")
async def owner_system_logs(lines: int = 120, user: dict = Depends(require_perm("view_logs"))):
    _, _ = _get_ctx()
    log_candidates = [
        cfg_mod.ROOT / "data" / "astra.log",
        cfg_mod.ROOT / "astra.log",
    ]
    out_lines: list[str] = []
    source = "none"
    for p in log_candidates:
        if p.exists() and p.is_file():
            source = str(p.name)
            try:
                content = p.read_text(encoding="utf-8", errors="replace").splitlines()
                out_lines = content[-max(10, min(500, int(lines))):]
            except Exception:
                pass
            break
    return {"source": source, "lines": out_lines}


# ---------------- database administration ----------------
@router.get("/api/owner/db/tables")
async def owner_db_tables(user: dict = Depends(require_perm("manage_db"))):
    db, cfg = _get_ctx()
    db_path = cfg_mod.resolve_path(cfg, "db_path")
    return {
        "path": str(db_path.name),
        "size_bytes": db_path.stat().st_size if db_path.exists() else 0,
        "tables": db.db_table_stats(),
    }


@router.post("/api/owner/db/vacuum")
async def owner_db_vacuum(user: dict = Depends(require_perm("manage_db"))):
    db, _ = _get_ctx()
    db.vacuum_db()
    db.add_audit_log(user["username"], "db_vacuum", "sqlite")
    return {"ok": True}


# ---------------- global theme & wallpaper ----------------
@router.post("/api/owner/theme")
async def owner_set_theme(req: ThemeConfigRequest,
                          user: dict = Depends(require_perm("manage_themes"))):
    db, cfg = _get_ctx()
    ui_cfg = cfg.setdefault("ui", {})
    if req.default_wallpaper is not None:
        ui_cfg["default_wallpaper"] = req.default_wallpaper
    if req.default_theme is not None and req.default_theme in ("dark", "light"):
        ui_cfg["default_theme"] = req.default_theme
    if req.animation_intensity is not None:
        ui_cfg["animation_intensity"] = max(0.0, min(1.0, float(req.animation_intensity)))
    with open(cfg_mod.CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    db.add_audit_log(user["username"], "theme_update", "ui", json.dumps(ui_cfg))
    return {"ok": True, "ui": ui_cfg}


# ---------------- multi-provider hub management ----------------
@router.get("/api/providers")
async def list_providers(user: dict = Depends(require_user_dep)):
    from .providers_hub import ProviderHub
    from .agent.classifier import RESPONSE_MODES
    db, cfg = _get_ctx()
    hub = ProviderHub(db=db, cfg=cfg)
    return {
        "providers": hub.list_effective_providers(),
        "response_modes": [
            {"id": k, "label": v["label"]} for k, v in RESPONSE_MODES.items()
        ],
    }


@router.post("/api/owner/providers")
async def upsert_provider(req: ProviderConfigRequest,
                          user: dict = Depends(require_perm("manage_providers"))):
    db, _ = _get_ctx()
    pid = req.id.strip().lower()
    if not pid or len(pid) > 32:
        raise HTTPException(400, "invalid provider id")
    row = db.upsert_provider_config(
        pid=pid,
        name=req.name.strip() or pid,
        kind=req.kind.strip() or "openai_compat",
        base_url=req.base_url.strip(),
        api_key_env=req.api_key_env.strip(),
        api_key_enc=req.api_key.strip(),
        default_model=req.default_model.strip(),
        enabled=req.enabled,
        priority=req.priority,
        cost_tier=req.cost_tier.strip() or "medium",
    )
    row.pop("api_key_enc", None)
    db.add_audit_log(user["username"], "provider_upsert", pid, f"enabled={req.enabled}")
    return {"ok": True, "provider": row}


@router.delete("/api/owner/providers/{pid}")
async def delete_provider(pid: str, user: dict = Depends(require_perm("manage_providers"))):
    db, _ = _get_ctx()
    db.delete_provider_config(pid)
    db.add_audit_log(user["username"], "provider_delete", pid)
    return {"ok": True}


@router.post("/api/owner/providers/{pid}/test")
async def test_provider_endpoint(pid: str, user: dict = Depends(require_perm("manage_providers"))):
    from .providers_hub import ProviderHub
    db, cfg = _get_ctx()
    hub = ProviderHub(db=db, cfg=cfg)
    return await hub.test_provider(pid)
