"""Astra Agent — FastAPI server: REST + SSE streaming + web UI + multi-user auth.

Run:  python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
Demo: ASTRA_MOCK=1 python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
import asyncio
import contextlib
import json
import re
import time
import uuid
from typing import List

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from . import auth as auth_mod
from . import config as cfg_mod
from . import knowledge as knowledge_mod
from . import memory as memory_mod
from . import owner_api
from . import rbac
from . import safety as safety_mod
from . import workspace_api
from . import tools
from . import vision as vision_mod
from . import voice
from .agent import autonomy
from .agent.core import auto_title, run_turn
from .db import Database
from . import provider
from .provider import get_provider
from .ratelimit import RateLimiter

ROOT = cfg_mod.ROOT
_cfg = cfg_mod.load_config()

# ---------------- global state ----------------
db = Database(cfg_mod.resolve_path(_cfg, "db_path"))
_global_sem = asyncio.Semaphore(int(_cfg.get("concurrency", 1)))
_session_locks: dict[str, asyncio.Lock] = {}
_cancel_flags: set[str] = set()
_locks_guard = asyncio.Lock()

# ---------- autonomous goals ----------
_goal_tasks: dict[str, asyncio.Task] = {}
_goal_subs: dict[str, set[asyncio.Queue]] = {}
_goal_subs_guard = asyncio.Lock()
_goal_cancel_flags: set[str] = set()


def _broadcast_goal(goal_id: str, evt: dict) -> None:
    for q in list(_goal_subs.get(goal_id, [])):
        try:
            q.put_nowait(evt)
        except asyncio.QueueFull:
            pass


async def _subscribe_goal(goal_id: str) -> asyncio.Queue:
    async with _goal_subs_guard:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        _goal_subs.setdefault(goal_id, set()).add(q)
        return q


async def _unsubscribe_goal(goal_id: str, q: asyncio.Queue) -> None:
    async with _goal_subs_guard:
        subs = _goal_subs.get(goal_id)
        if subs:
            subs.discard(q)
            if not subs:
                _goal_subs.pop(goal_id, None)


async def _run_goal_task(goal_id: str, goal_text: str, model: str,
                         model_key: str, owner: str):
    async def emit(evt: dict):
        _broadcast_goal(goal_id, evt)

    try:
        await autonomy.run_goal(goal_id, goal_text, model, emit,
                                lambda: goal_id in _goal_cancel_flags,
                                db, _cfg, _global_sem, owner=owner)
    except asyncio.CancelledError:
        db.fail_goal(goal_id, "cancelled")
        _broadcast_goal(goal_id, {"type": "goal_cancelled", "data": {}})
        raise
    finally:
        _goal_cancel_flags.discard(goal_id)


async def _get_session_lock(sid: str) -> asyncio.Lock:
    async with _locks_guard:
        lock = _session_locks.get(sid)
        if lock is None:
            lock = asyncio.Lock()
            _session_locks[sid] = lock
        return lock


# ---------------- auth dependency ----------------
def _owner_from(user: dict) -> str:
    return user["username"]


def require_user(authorization: str = Header(default="")) -> dict:
    """FastAPI dependency: returns the logged-in user dict or raises 401."""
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


def require_admin(user: dict = Depends(require_user)) -> dict:
    if not rbac.is_admin_or_owner(user):
        raise HTTPException(403, "admin only")
    return user


# ---------------- cloud self-healing ----------------
# Ordered by Groq free-tier TOKENS-PER-MINUTE allowance (bigger = fewer 429s):
#   llama-3.3-70b-versatile 12K · kimi-k2 10K · gpt-oss-120b 8K · qwen3-32b 6K
# (shared with the provider, which uses it for per-request 429 fallback)
_PREFERRED_CLOUD_MODELS = provider.PREFERRED_CLOUD_MODELS


async def _cloud_autofix() -> None:
    """Run once at startup: if the cloud brain is enabled but the configured
    model name isn't available on the user's key (Groq renames models over
    time), automatically switch to the best available model and turn on the
    fast lane. Fully background — the server never waits on it."""
    try:
        if cfg_mod.is_mock():
            return
        cfg = cfg_mod.load_config()
        cloud = cfg.get("cloud") or {}
        if not cloud.get("enabled") or not cfg_mod.cloud_enabled(cfg):
            return
        model = str(cloud.get("chat_model", "")).strip()
        if not model:
            return
        provider = get_provider()
        if not hasattr(provider, "cloud") or provider.cloud is None:
            return
        available = await provider.cloud.list_models()
        if not available:
            return  # /models blocked — the check_cloud tool handles that case
        best = None
        for candidate in _PREFERRED_CLOUD_MODELS:
            if candidate in available:
                best = candidate
                break
        if not best:
            best = available[0]
        if best == model:
            return  # already on the best model this key can use
        reason = ("not available" if model not in available
                  else "has a smaller rate-limit allowance")
        print(f"[cloud autofix] '{model}' {reason} on this key "
              f"-> switching to '{best}'")
        cloud["chat_model"] = best
        cloud["auto_use_all"] = True
        with open(cfg_mod.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        _cfg.setdefault("cloud", {})["chat_model"] = best
        _cfg["cloud"]["auto_use_all"] = True
        provider.cloud_chat = best
        print("[cloud autofix] done - all questions will now use the fast cloud brain")
    except Exception as e:  # noqa: BLE001 — never break startup
        print(f"[cloud autofix] skipped ({type(e).__name__}: {e})")


# ---------------- app ----------------
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"*** Astra Agent v{cfg_mod.VERSION} - cloud-fix build ***")
    cfg_mod.resolve_path(_cfg, "workspace_dir").mkdir(parents=True, exist_ok=True)
    db.mark_interrupted_goals()   # goals that were running during a restart
    asyncio.create_task(_cloud_autofix())   # self-heal the cloud brain silently
    yield
    for task in list(_goal_tasks.values()):
        task.cancel()
    await get_provider().close()


app = FastAPI(title="Astra Agent", lifespan=lifespan)
app.include_router(owner_api.router)
app.include_router(workspace_api.router)


@app.get("/static/{path:path}")
async def ui_static(path: str):
    base = (ROOT / "app" / "ui" / "static").resolve()
    target = (base / path.lstrip("/")).resolve()
    if base not in target.parents or not target.exists() or not target.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(target)

_limiter = RateLimiter()


def _client_key(request: Request) -> str:
    """Client identity for rate limiting (behind a proxy, use X-Forwarded-For)."""
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def protect(request: Request, call_next):
    """Rate limiting + security headers for every request."""
    pub = _cfg.get("public", {}) or {}
    path = request.url.path

    rl = pub.get("rate_limit", {}) or {}
    if path.startswith("/api") and path != "/api/health" and rl.get("enabled", True):
        allowed, retry = await _limiter.allow(
            _client_key(request),
            int(rl.get("requests", 120)),
            float(rl.get("window_seconds", 60)))
        if not allowed:
            return JSONResponse(
                {"detail": "Too many requests — please slow down."},
                status_code=429,
                headers={"Retry-After": str(max(1, int(retry)))})

    response = await call_next(request)

    # Security headers (always safe to send)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if pub.get("enabled"):
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("X-Robots-Tag", "noindex")
    return response


@app.get("/")
async def index():
    """Public website (marketing homepage) — the front door to Astra."""
    return FileResponse(ROOT / "app" / "ui" / "landing.html")


@app.get("/app")
async def app_ui():
    """The Astra chat application (login → chat)."""
    return FileResponse(ROOT / "app" / "ui" / "index.html")


@app.get("/tools")
async def tools_showcase():
    """Public showcase of every tool Astra has (no login needed)."""
    return FileResponse(ROOT / "app" / "ui" / "tools.html")


@app.get("/dashboard")
async def dashboard_ui():
    """The platform dashboard — one card per capability area (v5.10.0)."""
    return FileResponse(ROOT / "app" / "ui" / "dashboard.html")


@app.get("/api/dashboard")
async def api_dashboard():
    """The 11 platform areas with live tool counts (v5.10.0)."""
    from . import dashboard as dashboard_mod
    return {"areas": dashboard_mod.areas(set(tools.tool_names()))}


@app.get("/manifest.json")
async def manifest():
    """PWA manifest — lets phones install Astra like a real app."""
    return FileResponse(ROOT / "app" / "ui" / "manifest.json",
                        media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker():
    return FileResponse(ROOT / "app" / "ui" / "sw.js",
                        media_type="application/javascript")


@app.get("/icons/{name}")
async def icon(name: str):
    if name not in ("icon-192.png", "icon-512.png"):
        raise HTTPException(404, "not found")
    return FileResponse(ROOT / "app" / "ui" / "icons" / name,
                        media_type="image/png")


# ---------------- auth ----------------
class AuthSetupRequest(BaseModel):
    username: str
    password: str


class AuthLoginRequest(BaseModel):
    username: str
    password: str


def _valid_username(u: str) -> bool:
    return bool(re.fullmatch(r"[a-zA-Z0-9_.-]{2,32}", u or ""))


def _valid_password(p: str) -> bool:
    return len(p or "") >= 6


@app.get("/api/auth/status")
async def auth_status():
    return {
        "needs_setup": db.user_count() == 0,
        "mock": cfg_mod.is_mock(),
    }


@app.post("/api/auth/setup")
async def auth_setup(req: AuthSetupRequest):
    """First-run: create the admin account. Only works while no users exist."""
    if db.user_count() != 0:
        raise HTTPException(403, "An account already exists — use Log in instead.")
    if not _valid_username(req.username):
        raise HTTPException(400, "username must be 2-32 chars: letters, digits, . _ -")
    if not _valid_password(req.password):
        raise HTTPException(400, "password must be at least 6 characters")
    user_id = db.create_user(req.username.strip(),
                             auth_mod.hash_password(req.password), role="owner")
    # the first owner inherits any pre-multi-user data
    db.claim_unowned_rows(req.username.strip())
    token = auth_mod.new_token()
    ttl = float(_cfg.get("auth", {}).get("session_ttl_days", 30))
    db.add_token(user_id, auth_mod.token_digest(token), ttl_days=ttl)
    db.add_audit_log(req.username.strip(), "owner_setup", req.username.strip())
    return {"token": token, "username": req.username.strip(), "role": "owner"}


@app.post("/api/auth/login")
async def auth_login(req: AuthLoginRequest, request: Request):    # No accounts exist yet → guide the user to first-run setup instead of
    # a confusing "wrong username or password" (v5.10.2).
    if db.user_count() == 0:
        raise HTTPException(
            400, "No account exists yet — tap 'Set up Astra' to create "
                 "your account first.")
    # Brute-force protection: strict per-IP + per-username limit on login.
    ll = (_cfg.get("public", {}) or {}).get("login_limit", {}) or {}
    if ll.get("enabled", True):
        key = f"login:{_client_key(request)}:{req.username or ''}"
        allowed, retry = await _limiter.allow(
            key, int(ll.get("requests", 5)),
            float(ll.get("window_seconds", 60)))
        if not allowed:
            raise HTTPException(
                429, "Too many login attempts — try again in a minute.",
                headers={"Retry-After": str(max(1, int(retry)))})
    user = db.get_user_by_username((req.username or "").strip())
    if user is None or not auth_mod.verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "wrong username or password")
    token = auth_mod.new_token()
    ttl = float(_cfg.get("auth", {}).get("session_ttl_days", 30))
    db.add_token(user["id"], auth_mod.token_digest(token), ttl_days=ttl)
    return {"token": token, "username": user["username"], "role": user["role"]}


@app.post("/api/auth/logout")
async def auth_logout(authorization: str = Header(default="")):
    if authorization.startswith("Bearer "):
        db.revoke_token(auth_mod.token_digest(authorization[7:]))
    return {"ok": True}


@app.get("/api/auth/me")
async def auth_me(user: dict = Depends(require_user)):
    role = rbac.normalize_role(user.get("role"))
    return {
        "username": user["username"],
        "role": role,
        "tier": role,
        "permissions": user.get("permissions_list", []),
        "is_owner": role == "owner",
        "id": user["id"],
    }


@app.post("/api/auth/demo")
async def auth_demo():
    """One-click demo login — ONLY in demo/mock mode (v5.11.0).

    Never available on a real deployment (the Space or a PC with a real
    brain): config.is_mock() is False there, so this returns 404."""
    if not cfg_mod.is_mock():
        raise HTTPException(404, "demo login is only available in demo mode")
    username = "demo"
    user = db.get_user_by_username(username)
    if user is None:
        try:
            db.create_user(username, auth_mod.hash_password("demo123"),
                           role="admin")
            db.claim_unowned_rows(username)
            user = db.get_user_by_username(username)
        except Exception:  # noqa: BLE001
            user = db.get_user_by_username(username)
    token = auth_mod.new_token()
    db.add_token(user["id"], auth_mod.token_digest(token),
                 ttl_days=float(_cfg.get("auth", {}).get("session_ttl_days", 30)))
    return {"token": token, "username": username, "role": user["role"]}


# ---------------- account & privacy center (v5.9.0) ----------------
class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class RevokeSessionRequest(BaseModel):
    token_hash: str


class DeleteAccountRequest(BaseModel):
    confirm_username: str


class AdminResetRequest(BaseModel):
    new_password: str


@app.post("/api/auth/change-password")
async def change_password(req: ChangePasswordRequest,
                          authorization: str = Header(default=""),
                          user: dict = Depends(require_user)):
    """Self-service password change. Signs out every OTHER device."""
    if not auth_mod.verify_password(req.current_password,
                                    user["password_hash"]):
        raise HTTPException(400, "current password is wrong")
    if not _valid_password(req.new_password):
        raise HTTPException(400, "password must be at least 6 characters")
    new_hash = auth_mod.hash_password(req.new_password)
    db.set_password(user["id"], new_hash)
    db.delete_tokens_except(user["id"],
                            auth_mod.token_digest(authorization[7:]))
    return {"ok": True, "message": "password changed — other devices signed out"}


@app.get("/api/auth/sessions")
async def my_sessions(authorization: str = Header(default=""),
                      user: dict = Depends(require_user)):
    """The logged-in devices (login sessions) for this user."""
    current_hash = auth_mod.token_digest(authorization[7:])
    out = []
    for t in db.tokens_for_user(user["id"]):
        out.append({
            "token_hash": t["token_hash"][:12],
            "created_at": t["created_at"],
            "expires_at": t["expires_at"],
            "current": t["token_hash"] == current_hash,
        })
    return {"sessions": out}


@app.post("/api/auth/sessions/revoke")
async def revoke_session(req: RevokeSessionRequest,
                         authorization: str = Header(default=""),
                         user: dict = Depends(require_user)):
    """Sign out one of your other devices (not the current one)."""
    current_hash = auth_mod.token_digest(authorization[7:])
    if current_hash.startswith(req.token_hash):
        raise HTTPException(400, "use Logout to sign out this device")
    db.revoke_token_prefix(user["id"], req.token_hash)
    return {"ok": True}


def _gather_export(db, owner: str, username: str) -> dict:
    """Everything this user owns, as plain JSON."""
    from .tools import settings as settings_mod
    out = {
        "astra_export": True,
        "username": username,
        "version": cfg_mod.VERSION,
        "exported_at": time.time(),
        "profile": settings_mod.all_user_settings(db, owner),
    }
    sections = {}
    try:
        sections["memories"] = db.all_memories(owner)
    except Exception:  # noqa: BLE001
        pass
    try:
        convs = []
        for s in db.list_sessions(owner):
            s2 = dict(s)
            try:
                s2["messages"] = db.get_messages(s["id"], limit=500)
            except Exception:  # noqa: BLE001
                s2["messages"] = []
            convs.append(s2)
        sections["conversations"] = convs
    except Exception:  # noqa: BLE001
        pass
    try:
        projects = db.all_projects(owner)
        for p in projects:
            try:
                p["notes"] = db.project_notes(p["id"], owner)
            except Exception:  # noqa: BLE001
                p["notes"] = []
        sections["projects"] = projects
    except Exception:  # noqa: BLE001
        pass
    for key, fn in (
        ("reminders", lambda: db.all_reminders(owner)),
        ("todos", lambda: db.all_todos(owner)),
        ("habits", lambda: db.all_habits(owner)),
        ("habit_logs", lambda: db.habit_logs(owner)),
        ("expenses", lambda: db.expenses_since(owner, 0)),
        ("notes", lambda: db.all_notes(owner)),
        ("personal_goals", lambda: db.all_personal_goals(owner)),
        ("datasets", lambda: db.all_datasets(owner)),
        ("language_logs", lambda: db.language_logs(owner)),
        ("study_progress", lambda: db.study_progress_since(owner, 0)),
        ("iot_devices", lambda: db.iot_devices(owner)),
        ("iot_readings", lambda: db.iot_readings(owner)),
    ):
        try:
            sections[key] = fn()
        except Exception:  # noqa: BLE001
            pass
    try:
        ids = [i for i in
               db.get_meta(f"webwatch_index:{owner}", "").split(",") if i]
        sections["web_watches"] = [
            db.get_meta(f"webwatch:{owner}:{wid}", "") for wid in ids]
    except Exception:  # noqa: BLE001
        pass
    # v5.18.1: include the user's workspace FILES too — text files as
    # text (capped), everything else as base64, so "export everything"
    # really means everything.
    # v5.22.1: process smallest files FIRST so big media can never starve
    # small documents out of the export budget; over-budget binaries are
    # still listed, as metadata-only entries.
    try:
        import base64 as _b64
        ws = cfg_mod.workspace_for(_cfg, owner)
        files = {}
        total = 0
        all_files = [p for p in ws.rglob("*") if p.is_file()]
        all_files.sort(key=lambda p: p.stat().st_size)
        for p in all_files:
            try:
                rel = str(p.relative_to(ws))
                size = p.stat().st_size
                is_text = (size <= 500_000 and p.suffix.lower() in (
                    ".txt", ".md", ".csv", ".json", ".html", ".htm",
                    ".py", ".js", ".css", ".log", ".ini", ".cfg",
                    ".yml", ".yaml", ".xml"))
                if not is_text and total + size > 10_000_000:
                    files[rel] = {"size": size, "encoding": "omitted",
                                  "data": ""}
                    continue
                total += size
                if is_text:
                    files[rel] = {"size": size, "encoding": "text",
                                  "data": p.read_text(
                                      encoding="utf-8", errors="replace")[:100_000]}
                else:
                    files[rel] = {"size": size, "encoding": "base64",
                                  "data": _b64.b64encode(
                                      p.read_bytes()).decode()[:1_500_000]}
            except Exception:  # noqa: BLE001
                continue
        sections["files"] = files
    except Exception:  # noqa: BLE001
        pass
    out["data"] = sections
    return out


@app.get("/api/account/export")
async def export_account(user: dict = Depends(require_user)):
    """Download everything Astra has about you as a JSON file."""
    payload = _gather_export(db, _owner_from(user), user["username"])
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return JSONResponse(
        payload,
        headers={"Content-Disposition":
                 f'attachment; filename="astra-export-{user["username"]}-{stamp}.json"'})


@app.post("/api/account/delete")
async def delete_account(req: DeleteAccountRequest,
                         user: dict = Depends(require_user)):
    """Permanently delete this account and ALL of its private data.
    Requires the username typed back as confirmation."""
    if req.confirm_username.strip() != user["username"]:
        raise HTTPException(400, "type your username exactly to confirm")
    if user.get("role") == "admin" and db.admin_count() <= 1:
        raise HTTPException(400, "you are the last admin — create another "
                                 "admin before deleting this account")
    _purge_user_files(_owner_from(user))
    db.delete_user(user["id"])
    return {"ok": True, "message": "account and all its data deleted"}


def _purge_user_files(owner: str) -> None:
    """v5.18.1: remove the user's FILES from disk too — workspace folder
    and generated/uploaded images. Called BEFORE db.delete_user wipes the
    rows (so we can still list the image paths)."""
    import shutil as _shutil
    try:
        _shutil.rmtree(cfg_mod.workspace_for(_cfg, owner),
                       ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass
    try:
        for img in db.images_for_owner(owner):
            try:
                (vision_mod.uploads_dir(_cfg)
                 / str(img.get("path") or "")).unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


@app.post("/api/admin/users/{username}/reset-password")
async def admin_reset_password(username: str, req: AdminResetRequest,
                               user: dict = Depends(require_admin)):
    """Admin resets a user's password (signs out all their sessions)."""
    target = db.get_user_by_username(username)
    if not target:
        raise HTTPException(404, "user not found")
    if rbac.normalize_role(target.get("role")) == "owner" and not rbac.is_owner(user):
        raise HTTPException(403, "cannot reset the permanent owner's password")
    if not _valid_password(req.new_password):
        raise HTTPException(400, "password must be at least 6 characters")
    if not db.reset_user_password(username,
                                  auth_mod.hash_password(req.new_password)):
        raise HTTPException(404, "user not found")
    db.add_audit_log(user["username"], "admin_reset_password", username)
    return {"ok": True, "message": f"password reset for {username}"}


# ---------------- admin ----------------
class AdminUserRequest(BaseModel):
    username: str
    password: str
    role: str = "user"


class AdminConfigRequest(BaseModel):
    concurrency: int | None = None
    public_mode: bool | None = None
    safety_enabled: bool | None = None
    rate_requests: int | None = None


@app.get("/api/admin/stats")
async def admin_stats(user: dict = Depends(require_admin)):
    return db.admin_stats()


@app.get("/api/admin/users")
async def admin_list_users(user: dict = Depends(require_admin)):
    return {"users": db.list_users()}


@app.post("/api/admin/users")
async def admin_create_user(req: AdminUserRequest,
                            user: dict = Depends(require_admin)):
    if not _valid_username(req.username):
        raise HTTPException(400, "username must be 2-32 chars: letters, digits, . _ -")
    if not _valid_password(req.password):
        raise HTTPException(400, "password must be at least 6 characters")
    role = rbac.normalize_role(req.role)
    if role == "owner":
        raise HTTPException(403, "cannot create another owner account")
    if role == "admin" and not rbac.is_owner(user):
        raise HTTPException(403, "only the permanent owner can create admin accounts")
    try:
        uid = db.create_user(req.username.strip(),
                             auth_mod.hash_password(req.password), role=role)
    except Exception:
        raise HTTPException(409, "username already exists")
    db.add_audit_log(user["username"], "admin_create_user", req.username.strip(), f"role={role}")
    return {"id": uid, "username": req.username.strip(), "role": role}


@app.delete("/api/admin/users/{user_id}")
async def admin_delete_user(user_id: int, user: dict = Depends(require_admin)):
    if user_id == user["id"]:
        raise HTTPException(400, "you cannot delete your own account")
    target = db.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(404, "user not found")
    if rbac.normalize_role(target.get("role")) == "owner":
        raise HTTPException(403, "permanent owner account cannot be deleted")
    _purge_user_files(target["username"])
    db.delete_user(user_id)
    db.add_audit_log(user["username"], "admin_delete_user", target["username"])
    return {"ok": True}


@app.patch("/api/admin/config")
async def admin_config(req: AdminConfigRequest,
                       user: dict = Depends(require_admin)):
    global _global_sem
    pub = _cfg.setdefault("public", {})
    pub.setdefault("rate_limit", {})

    if req.concurrency is not None:
        if not 1 <= req.concurrency <= 4:
            raise HTTPException(400, "concurrency must be between 1 and 4")
        _cfg["concurrency"] = req.concurrency
        _global_sem = asyncio.Semaphore(req.concurrency)
    if req.public_mode is not None:
        pub["enabled"] = bool(req.public_mode)
    if req.safety_enabled is not None:
        pub.setdefault("safety", {})["enabled"] = bool(req.safety_enabled)
    if req.rate_requests is not None:
        if not 10 <= req.rate_requests <= 10000:
            raise HTTPException(400, "rate_requests must be between 10 and 10000")
        pub["rate_limit"]["requests"] = int(req.rate_requests)

    with open(cfg_mod.CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(_cfg, f, indent=2)
    return {
        "concurrency": _cfg.get("concurrency", 1),
        "public": pub,
    }


# ---------------- info ----------------
@app.get("/api/health")
async def health():
    provider = get_provider()
    ollama = await provider.check()
    missing = []
    for key in cfg_mod.enabled_model_keys(_cfg):
        name = cfg_mod.model_name(_cfg, key)
        if name not in ollama.get("installed", []):
            missing.append(name)
    embed_name = cfg_mod.embed_model_name(_cfg)
    if embed_name and embed_name not in ollama.get("installed", []):
        missing.append(embed_name)
    cloud_info = ollama.get("cloud") or {}
    cloud_ready = bool(cloud_info.get("enabled") and cloud_info.get("reachable"))
    return {
        "version": cfg_mod.VERSION,
        "mock": cfg_mod.is_mock(),
        "ollama": ollama,
        "cloud": cloud_info,
        "missing_models": missing,
        # A cloud-brain server (no Ollama) counts as ready when its
        # cloud API answers — this is the 24/7 server mode.
        "ready": (ollama.get("ok") and not missing) or cloud_ready,
    }


@app.get("/api/config")
async def get_config():
    models_out = []
    for key in cfg_mod.enabled_model_keys(_cfg):
        spec = _cfg["models"][key]
        models_out.append({"key": key, "name": spec["name"], "role": spec["role"]})
    if cfg_mod.cloud_enabled(_cfg):
        models_out.append({
            "key": "cloud",
            "name": cfg_mod.cloud_model_name(_cfg),
            "role": "GPT-4-class cloud API (costs money, needs internet)",
        })
    return {
        "agent_name": _cfg.get("agent_name", "Astra"),
        "tagline": _cfg.get("tagline", ""),
        "mock": cfg_mod.is_mock(),
        "models": models_out,
        "routing": {"auto_enabled": _cfg.get("routing", {}).get("auto_enabled", True)},
        "memory_enabled": _cfg.get("memory", {}).get("enabled", True),
        "knowledge_enabled": _cfg.get("knowledge", {}).get("enabled", True),
        "vision_enabled": _cfg.get("vision", {}).get("enabled", True),
        "voice_enabled": _cfg.get("voice", {}).get("enabled", True),
        "goals_enabled": _cfg.get("goals", {}).get("enabled", True),
        "auth_enabled": True,
        "concurrency": _cfg.get("concurrency", 1),
        "public": {
            "enabled": (_cfg.get("public", {}) or {}).get("enabled", False),
            "rate_limit": (_cfg.get("public", {}) or {}).get("rate_limit", {}),
            "safety": (_cfg.get("public", {}) or {}).get("safety", {}),
        },
        "cloud": {
            "enabled": cfg_mod.cloud_enabled(_cfg),
            "model": cfg_mod.cloud_model_name(_cfg),
            "auto_use": (_cfg.get("cloud", {}) or {}).get("auto_use", False),
            "configured": bool(((_cfg.get("cloud", {}) or {}).get("enabled")) and ((_cfg.get("cloud", {}) or {}).get("base_url"))),
            "needs_key": bool(((_cfg.get("cloud", {}) or {}).get("enabled"))) and not cfg_mod.cloud_enabled(_cfg),
            "name": "Groq" if "groq" in ((_cfg.get("cloud", {}) or {}).get("base_url", "")).lower()
                    else "OpenAI-compatible API",
        },
    }


class AgentModeRequest(BaseModel):
    mode: str


@app.get("/api/agent-mode")
async def get_agent_mode(user: dict = Depends(require_user)):
    """Current agent mode for this user (v5.4.0)."""
    from .tools import agents as agents_mod
    mode = agents_mod.get_mode(db, _owner_from(user))
    emoji, name, _p, _h, _t = agents_mod.AGENTS.get(mode, agents_mod.AGENTS["general"])
    return {"mode": mode, "emoji": emoji, "name": name,
            "available": list(agents_mod.AGENTS.keys())}


@app.post("/api/agent-mode")
async def set_agent_mode(req: AgentModeRequest, user: dict = Depends(require_user)):
    """Switch the user's agent mode (v5.4.0)."""
    from .tools import agents as agents_mod
    mode = str(req.mode).strip().lower()
    if mode not in agents_mod.AGENTS:
        raise HTTPException(400, "unknown mode; available: "
                            + ", ".join(agents_mod.AGENTS))
    agents_mod.set_mode(db, _owner_from(user), mode)
    emoji, name, _p, _h, _t = agents_mod.AGENTS[mode]
    return {"ok": True, "mode": mode, "emoji": emoji, "name": name}


@app.get("/api/tools")
async def list_tools():
    return {"tools": tools.tool_names()}


# ---------------- personal settings (v5.8.0) ----------------
class SettingsRequest(BaseModel):
    name: str | None = None
    home: str | None = None
    city: str | None = None
    language: str | None = None
    voice: str | None = None


@app.get("/api/settings")
async def get_settings(user: dict = Depends(require_user)):
    """This user's own personal settings + counts of their private stuff."""
    from .tools import settings as settings_mod
    owner = _owner_from(user)
    s = settings_mod.all_user_settings(db, owner)
    c = settings_mod._counts(db, owner,
                             cfg_mod.workspace_for(_cfg, owner))
    return {"settings": s, "counts": c}


@app.post("/api/settings")
async def post_settings(req: SettingsRequest,
                        user: dict = Depends(require_user)):
    """Change this user's own personal settings (v5.8.0)."""
    from .tools import settings as settings_mod
    owner = _owner_from(user)
    allowed = settings_mod._ALLOWED_KEYS
    choices = settings_mod._KEY_VALUES
    changed = {}
    for key in allowed:
        value = getattr(req, key)
        if value is None:
            continue
        value = str(value).strip()
        # v5.18.0: an EMPTY field must not wipe a saved value (the UI
        # sends only the fields it shows; blanks mean "leave as is").
        if value == "":
            continue
        if key == "name" and len(value) > 30:
            raise HTTPException(400, "name is too long (max 30 characters)")
        if key in ("home", "city") and len(value) > 60:
            raise HTTPException(400, "value too long (max 60 characters)")
        if key in choices and value.lower() not in choices[key]:
            raise HTTPException(400, f"{key} must be one of: "
                                + ", ".join(choices[key]))
        settings_mod.set_user_setting(db, owner, key, value)
        changed[key] = value
    return {"ok": True, "changed": changed}


# ---------------- workspace file downloads (v5.12.0) ----------------
@app.get("/api/files")
async def download_workspace_file(path: str, token: str = "",
                                  authorization: str = Header(default="")):
    """Download a file from THIS user's private workspace. The chat's
    <a download> links can't send headers, so a ?token= query param also
    works (v5.18.0) — same as the image endpoint."""
    user = None
    if authorization.startswith("Bearer "):
        user = db.get_user_by_token(auth_mod.token_digest(authorization[7:]))
    if user is None and token:
        user = db.get_user_by_token(auth_mod.token_digest(token))
    if user is None:
        raise HTTPException(401, "invalid or expired session")
    owner = _owner_from(user)
    ws = cfg_mod.workspace_for(_cfg, owner).resolve()
    p = (ws / str(path).replace("\\", "/")).resolve()
    if p != ws and ws not in p.parents:
        raise HTTPException(404, "file not found")
    if not p.is_file():
        raise HTTPException(404, "file not found")
    return FileResponse(p, filename=p.name)


# ---------------- sessions ----------------
@app.get("/api/sessions")
async def list_sessions(user: dict = Depends(require_user)):
    return {"sessions": db.list_sessions(_owner_from(user))}


@app.post("/api/sessions")
async def create_session(user: dict = Depends(require_user)):
    sid = uuid.uuid4().hex[:12]
    db.create_session(sid, owner=_owner_from(user))
    return {"id": sid}


@app.get("/api/sessions/{sid}/messages")
async def get_messages(sid: str, user: dict = Depends(require_user)):
    if not db.get_session(sid, owner=_owner_from(user)):
        raise HTTPException(404, "session not found")
    return {"messages": db.get_messages(sid)}


@app.patch("/api/sessions/{sid}")
async def patch_session(sid: str, body: dict,
                        user: dict = Depends(require_user)):
    sess = db.get_session(sid, owner=_owner_from(user))
    if not sess:
        raise HTTPException(404, "session not found")
    if "title" in body and body["title"]:
        db.set_session_title(sid, str(body["title"])[:80], _owner_from(user))
    if "model" in body and body["model"]:
        db.set_session_model(sid, str(body["model"]), _owner_from(user))
    return {"ok": True}


@app.delete("/api/sessions/{sid}")
async def delete_session(sid: str, user: dict = Depends(require_user)):
    db.delete_session(sid, _owner_from(user))
    return {"ok": True}


# ---------------- chat (SSE) ----------------
class ChatRequest(BaseModel):
    message: str
    model: str = "auto"
    image_id: str = ""


@app.post("/api/sessions/{sid}/chat")
async def chat(sid: str, req: ChatRequest,
               user: dict = Depends(require_user)):
    owner = _owner_from(user)
    sess = db.get_session(sid, owner=owner)
    if not sess:
        raise HTTPException(404, "session not found")
    message = req.message.strip()
    if not message:
        raise HTTPException(400, "empty message")
    ok, reason = safety_mod.check_text(message, _cfg)
    if not ok:
        raise HTTPException(400, "Content policy: " + reason)

    lock = await _get_session_lock(sid)

    async def sse():
        def fmt(evt: dict) -> str:
            return f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"

        if lock.locked():
            yield fmt({"type": "queued", "data": {}})

        async with lock:
            _cancel_flags.discard(sid)

            def cancelled() -> bool:
                return sid in _cancel_flags

            async with _global_sem:
                if db.count_messages(sid) == 0 and db.get_session(sid, owner=owner)["title"] in ("New chat", ""):
                    db.set_session_title(sid, auto_title(message), owner)

                events: asyncio.Queue = asyncio.Queue()

                async def collector(evt: dict):
                    await events.put(evt)

                async def turn_wrapper():
                    try:
                        image_ids = [req.image_id.strip()] if req.image_id.strip() else []
                        await run_turn(sid, message, req.model, collector,
                                       cancelled, db, _cfg, image_ids=image_ids,
                                       owner=owner)
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:  # noqa: BLE001 — never leave the UI hanging
                        await collector({"type": "error",
                                         "data": {"message": f"Agent error: {type(e).__name__}: {e}"}})

                turn = asyncio.create_task(turn_wrapper())

                while True:
                    try:
                        evt = await asyncio.wait_for(events.get(), timeout=300)
                    except asyncio.TimeoutError:
                        turn.cancel()
                        evt = {"type": "error",
                               "data": {"message": "The turn timed out (5 min) and was stopped."}}
                    yield fmt(evt)
                    if evt["type"] in ("done", "error"):
                        break
                if not turn.done():
                    with contextlib.suppress(Exception):
                        turn.cancel()
                        await turn
                _cancel_flags.discard(sid)

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.post("/api/sessions/{sid}/stop")
async def stop_chat(sid: str, user: dict = Depends(require_user)):
    _cancel_flags.add(sid)
    return {"ok": True}


# ---------------- knowledge (document Q&A) ----------------
@app.get("/api/knowledge/status")
async def knowledge_status(user: dict = Depends(require_user)):
    docs = db.all_documents(_owner_from(user))
    total_chunks = sum(d["chunks"] for d in docs)
    return {"enabled": _cfg.get("knowledge", {}).get("enabled", True),
            "documents": len(docs),
            "chunks": total_chunks}


@app.post("/api/knowledge/upload")
async def upload_knowledge(files: List[UploadFile] = File(...),
                           user: dict = Depends(require_user)):
    provider = get_provider()
    embed_model = cfg_mod.embed_model_name(_cfg)
    results = []
    for f in files:
        name = f.filename or "document"
        # SAFETY (v5.2.0): reject dangerous file types before reading them
        from .tools.safetytools import file_danger
        _dangers = file_danger(name.replace("\\", "/").split("/")[-1])
        if _dangers:
            results.append({"ok": False, "name": name,
                            "error": "blocked for safety: " + "; ".join(_dangers)})
            continue
        try:
            # UPLOAD CAP (v5.18.3): bound memory use — read at most 25 MB
            # per document instead of the whole upload.
            data = await f.read(25 * 1024 * 1024 + 1)
            if len(data) > 25 * 1024 * 1024:
                results.append({"ok": False, "name": name,
                                "error": "document too large (max 25 MB)"})
                continue
            summary = await knowledge_mod.add_document(
                db, provider, embed_model, name, data, owner=_owner_from(user))
            results.append({"ok": True, **summary})
        except ValueError as e:
            results.append({"ok": False, "name": name, "error": str(e)})
        except Exception as e:  # noqa: BLE001
            results.append({"ok": False, "name": name,
                            "error": f"{type(e).__name__}: {e}"})
    return {"results": results}


@app.get("/api/knowledge/docs")
async def list_documents(user: dict = Depends(require_user)):
    return {"documents": db.all_documents(_owner_from(user))}


@app.delete("/api/knowledge/docs/{doc_id}")
async def delete_document(doc_id: int, user: dict = Depends(require_user)):
    if not db.get_document(doc_id, owner=_owner_from(user)):
        raise HTTPException(404, "document not found")
    db.delete_document(doc_id, _owner_from(user))
    return {"ok": True}


@app.get("/api/knowledge/search")
async def search_knowledge(q: str = "", user: dict = Depends(require_user)):
    q = (q or "").strip()
    if not q:
        raise HTTPException(400, "query required")
    provider = get_provider()
    embed_model = cfg_mod.embed_model_name(_cfg)
    k_cfg = _cfg.get("knowledge", {})
    hits = await knowledge_mod.search(q, db, provider, embed_model,
                                      int(k_cfg.get("top_k", 4)),
                                      owner=_owner_from(user))
    return {"hits": hits}


# ---------------- voice ----------------
@app.get("/api/voice/status")
async def voice_status():
    return voice.voice_status(_cfg)


@app.post("/api/voice/transcribe")
async def transcribe_audio(audio: UploadFile = File(...),
                           user: dict = Depends(require_user)):
    data = await audio.read()
    if not data:
        raise HTTPException(400, "empty audio")
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "recording too large (max 25 MB)")
    text, err = await voice.transcribe(data, _cfg)
    if text is None:
        raise HTTPException(503, err or "transcription failed")
    return {"text": text}


class AgentModeRequest(BaseModel):
    mode: str

class VoiceTTSRequest(BaseModel):
    text: str


@app.post("/api/voice/note")
async def voice_note(file: UploadFile = File(...),
                     user: dict = Depends(require_user)):
    """Transcribe an uploaded audio file (meeting recording / voice memo)
    and save it as a note. (v4.3.0)"""
    # UPLOAD CAP (v5.18.3): read at most 25 MB — before, the whole file
    # landed in memory and only THEN got size-checked.
    data = await file.read(25 * 1024 * 1024 + 1)
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(400, "audio file too large (max 25 MB)")
    if not data:
        raise HTTPException(400, "empty audio file")
    text, err = await voice.transcribe(data, _cfg)
    if not text:
        raise HTTPException(503, err or "transcription failed")
    nid = db.add_note(_owner_from(user), text, kind="voice")
    return {"ok": True, "text": text, "note_id": nid}


@app.post("/api/voice/tts")
async def tts(req: VoiceTTSRequest, user: dict = Depends(require_user)):
    text = (req.text or "").strip()[:2000]
    if not text:
        raise HTTPException(400, "empty text")
    out = await voice.synthesize(text, _cfg)
    if "error" in out:
        raise HTTPException(503, out["error"])
    return out


@app.get("/api/voice/audio/{name}")
async def voice_audio(name: str, user: dict = Depends(require_user)):
    if not re.fullmatch(r"[0-9a-f]{32}\.(wav|mp3)", name):
        raise HTTPException(404, "not found")
    p = voice.cache_dir(_cfg) / name
    if not p.exists():
        raise HTTPException(404, "not found")
    media = "audio/wav" if name.endswith(".wav") else "audio/mpeg"
    return FileResponse(p, media_type=media)


# ---------------- vision ----------------
@app.get("/api/vision/status")
async def vision_status():
    provider = get_provider()
    enabled = vision_mod.vision_enabled(_cfg)
    model = vision_mod.vision_model_name(_cfg)
    installed = False
    if not cfg_mod.is_mock():
        check = await provider.check()
        installed = model in check.get("installed", [])
    return {"enabled": enabled, "model": model,
            "installed": installed or cfg_mod.is_mock(),
            "mock": cfg_mod.is_mock()}


@app.post("/api/vision/upload")
async def upload_image(file: UploadFile = File(...),
                       user: dict = Depends(require_user)):
    if not vision_mod.vision_enabled(_cfg):
        raise HTTPException(503, "Vision is disabled in config.json")
    # UPLOAD CAP (v5.18.2): bound memory use — read at most 16 MB.
    data = await file.read(16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024:
        raise HTTPException(400, "image is too large (max 16 MB)")
    # SAFETY (v5.2.0): images must actually be images
    from .tools.safetytools import file_danger
    _fname = (file.filename or "image").replace("\\", "/").split("/")[-1]
    if file_danger(_fname):
        raise HTTPException(400, "blocked for safety: suspicious file type")
    try:
        out = await vision_mod.process_upload(db, get_provider(), _cfg,
                                              file.filename or "image", data,
                                              owner=_owner_from(user))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return out


@app.get("/api/vision/image/{image_id}")
async def get_image_file(image_id: str, token: str = "",
                         authorization: str = Header(default="")):
    # v5.15.0: <img> tags can't send Authorization headers, so the chat
    # passes the login token as a ?token= query param. Either one works.
    user = None
    if authorization.startswith("Bearer "):
        user = db.get_user_by_token(auth_mod.token_digest(authorization[7:]))
    if user is None and token:
        user = db.get_user_by_token(auth_mod.token_digest(token))
    if user is None:
        raise HTTPException(401, "invalid or expired session")
    if not re.fullmatch(r"[0-9a-f]{12}", image_id):
        raise HTTPException(404, "not found")
    img = db.get_image(image_id, owner=_owner_from(user))
    if img is None:
        raise HTTPException(404, "not found")
    p = vision_mod.uploads_dir(_cfg) / img["path"]
    if not p.exists():
        raise HTTPException(404, "image file missing")
    # GIF-FIX (v5.20.0): serve the correct content type so animated
    # videos (GIFs) actually play inline instead of a broken JPEG tag.
    ext = p.suffix.lower().lstrip(".")
    media = {"gif": "image/gif", "png": "image/png", "webp": "image/webp",
             "jpg": "image/jpeg", "jpeg": "image/jpeg"}.get(ext,
                                                            "image/jpeg")
    return FileResponse(p, media_type=media)


# ---------------- autonomous goals ----------------
class GoalRequest(BaseModel):
    goal: str
    model: str = "auto"


def _pick_goal_model(preferred: str) -> tuple:
    enabled = cfg_mod.enabled_model_keys(_cfg)
    if cfg_mod.cloud_enabled(_cfg):
        enabled.append("cloud")
    if preferred in enabled:
        key = preferred
    elif "smart" in enabled:
        key = "smart"
    elif enabled:
        key = enabled[0]
    else:
        raise HTTPException(503, "no enabled models")
    if key == "cloud":
        return key, cfg_mod.cloud_model_name(_cfg)
    return key, cfg_mod.model_name(_cfg, key)


@app.post("/api/goals")
async def create_goal(req: GoalRequest, user: dict = Depends(require_user)):
    goal_text = req.goal.strip()
    if not goal_text:
        raise HTTPException(400, "goal is empty")
    if len(goal_text) > 2000:
        raise HTTPException(400, "goal too long (max 2000 chars)")
    ok, reason = safety_mod.check_text(goal_text, _cfg)
    if not ok:
        raise HTTPException(400, "Content policy: " + reason)
    model_key, model = _pick_goal_model(req.model)
    owner = _owner_from(user)

    goal_id = uuid.uuid4().hex[:12]
    db.create_goal(goal_id, goal_text[:80], goal_text, owner=owner)
    task = asyncio.create_task(_run_goal_task(goal_id, goal_text, model,
                                              model_key, owner))
    _goal_tasks[goal_id] = task

    def _cleanup(t):
        _goal_tasks.pop(goal_id, None)

    task.add_done_callback(_cleanup)
    return {"id": goal_id, "model": model_key}


@app.get("/api/goals")
async def list_goals(user: dict = Depends(require_user)):
    return {"goals": db.list_goals(_owner_from(user))}


@app.get("/api/goals/{goal_id}")
async def get_goal(goal_id: str, user: dict = Depends(require_user)):
    goal = db.get_goal(goal_id, owner=_owner_from(user))
    if goal is None:
        raise HTTPException(404, "task not found")
    return {"goal": goal}


@app.get("/api/goals/{goal_id}/stream")
async def goal_stream(goal_id: str, user: dict = Depends(require_user)):
    if db.get_goal(goal_id, owner=_owner_from(user)) is None:
        raise HTTPException(404, "task not found")

    async def sse():
        q = await _subscribe_goal(goal_id)
        try:
            yield "data: {\"type\": \"connected\", \"data\": {}}\n\n"
            # FAST-GOAL FIX (v5.18.4): a quick task can finish BEFORE this
            # stream subscribes — the terminal event would be broadcast to
            # nobody and the client would hang on heartbeats forever. If
            # the goal is already terminal, replay the final event from
            # the stored state and close.
            g = db.get_goal(goal_id, owner=_owner_from(user))
            if g and g.get("status") == "done":
                yield f"data: {json.dumps({'type': 'goal_done', 'data': {'report': g.get('report') or '', 'report_file': g.get('report_file') or ''}}, ensure_ascii=False)}\n\n"
                return
            if g and g.get("status") == "failed":
                yield f"data: {json.dumps({'type': 'goal_error', 'data': {'message': g.get('error') or 'failed'}}, ensure_ascii=False)}\n\n"
                return
            if g and g.get("status") == "cancelled":
                yield "data: {\"type\": \"goal_cancelled\", \"data\": {}}\n\n"
                return
            while True:
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=25)
                except asyncio.TimeoutError:
                    yield "data: {\"type\": \"heartbeat\", \"data\": {}}\n\n"
                    continue
                yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
                if evt["type"] in ("goal_done", "goal_error", "goal_cancelled"):
                    return
        finally:
            await _unsubscribe_goal(goal_id, q)

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.post("/api/goals/{goal_id}/stop")
async def stop_goal(goal_id: str, user: dict = Depends(require_user)):
    if db.get_goal(goal_id, owner=_owner_from(user)) is None:
        raise HTTPException(404, "task not found")
    _goal_cancel_flags.add(goal_id)
    task = _goal_tasks.get(goal_id)
    if task and not task.done():
        task.cancel()
    return {"ok": True}


@app.delete("/api/goals/{goal_id}")
async def delete_goal(goal_id: str, user: dict = Depends(require_user)):
    _goal_cancel_flags.add(goal_id)
    task = _goal_tasks.get(goal_id)
    if task and not task.done():
        task.cancel()
    db.delete_goal(goal_id, _owner_from(user))
    return {"ok": True}


# ---------------- memory ----------------
class MemoryRequest(BaseModel):
    action: str
    query: str = ""
    fact: str = ""


@app.get("/api/memory")
async def get_memories(user: dict = Depends(require_user)):
    mems = db.all_memories(_owner_from(user))
    return {"memories": [{"id": m["id"], "text": m["text"]} for m in mems]}


@app.post("/api/memory")
async def memory_action(req: MemoryRequest, user: dict = Depends(require_user)):
    provider = get_provider()
    embed_model = cfg_mod.embed_model_name(_cfg)
    owner = _owner_from(user)
    action = req.action
    if action == "search":
        if not req.query.strip():
            raise HTTPException(400, "query required")
        hits = await memory_mod.recall(req.query, db, provider, embed_model,
                                       int(_cfg["memory"].get("top_k", 4)),
                                       owner=owner)
        return {"hits": hits}
    if action == "add":
        if not req.fact.strip():
            raise HTTPException(400, "fact required")
        ok, reason = safety_mod.check_text(req.fact, _cfg)
        if not ok:
            raise HTTPException(400, "Content policy: " + reason)
        vec = None
        if embed_model:
            with contextlib.suppress(Exception):
                vec = await provider.embed(req.fact, embed_model)
        mid = db.add_memory(req.fact, vec, owner=owner)
        return {"id": mid}
    if action == "clear":
        db.clear_memories(owner)
        return {"ok": True}
    raise HTTPException(400, f"unknown action '{action}'")


@app.delete("/api/memory/{mid}")
async def delete_memory(mid: int, user: dict = Depends(require_user)):
    db.delete_memory(mid, _owner_from(user))
    return {"ok": True}


# ---------------- friendly 404 (v3.5.0) ----------------
@app.exception_handler(StarletteHTTPException)
async def http_exc_handler(request: Request, exc: StarletteHTTPException):
    """Pretty 404 page for browsers; clean JSON for API clients."""
    if exc.status_code == 404:
        if request.url.path.startswith("/api"):
            return JSONResponse({"detail": "not found"}, status_code=404)
        return FileResponse(ROOT / "app" / "ui" / "404.html", status_code=404)
    return JSONResponse({"detail": str(exc.detail)}, status_code=exc.status_code)
