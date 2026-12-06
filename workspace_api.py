"""Astra Agent — Workspace API: Multi-Agent Orchestrator, Memory CRUD,
Project ZIP Upload/Modify/Export, and Custom Wallpaper Upload.
"""
import io
import os
import uuid
import zipfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from . import config as cfg_mod
from .agent.orchestrator import orchestrate
from .agent.specialists import list_specialists
from .owner_api import require_user_dep
from .provider import get_provider

router = APIRouter(tags=["workspace"])

_MAX_ZIP_BYTES = 25 * 1024 * 1024
_MAX_WALLPAPER_BYTES = 8 * 1024 * 1024
_ALLOWED_IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _ctx():
    from .main import _cfg, db
    return db, _cfg


def _project_dir(cfg: dict, owner: str, pid: int) -> Path:
    base = cfg_mod.workspace_for(cfg, owner).resolve()
    p = (base / "projects" / str(int(pid))).resolve()
    if base not in p.parents:
        raise HTTPException(400, "invalid project path")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe_project_file(pdir: Path, rel: str) -> Path:
    target = (pdir / rel.replace("\\", "/").lstrip("/")).resolve()
    if target != pdir and pdir not in target.parents:
        raise HTTPException(400, "path escapes project workspace")
    return target


# ---------------- 15 Specialized Agents & Orchestrator ----------------
class OrchestrateRequest(BaseModel):
    prompt: str
    agents: Optional[list[str]] = None


@router.get("/api/agents")
async def get_agents(user: dict = Depends(require_user_dep)):
    return {"agents": list_specialists()}


@router.post("/api/orchestrate")
async def run_orchestrate(req: OrchestrateRequest,
                          user: dict = Depends(require_user_dep)):
    prompt = (req.prompt or "").strip()
    if not prompt:
        raise HTTPException(400, "prompt is required")
    db, cfg = _ctx()
    return await orchestrate(
        prompt, db=db, cfg=cfg, owner=user["username"], agents_override=req.agents
    )


# ---------------- Memory Edit & Summarization ----------------
class MemoryUpdateRequest(BaseModel):
    text: str


@router.put("/api/memory/{mid}")
async def update_memory(mid: int, req: MemoryUpdateRequest,
                        user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(400, "memory text cannot be empty")
    owner = user["username"]
    rows = db.all_memories(owner)
    if not any(int(r["id"]) == int(mid) for r in rows):
        raise HTTPException(404, "memory not found")
    embed_model = cfg_mod.embed_model_name(cfg)
    emb = []
    if embed_model:
        try:
            emb = await get_provider().embed(text, embed_model)
        except Exception:
            emb = []
    db.delete_memory(mid, owner=owner)
    new_id = db.add_memory(text, emb, owner=owner)
    return {"ok": True, "id": new_id, "text": text}


@router.post("/api/memory/summarize")
async def summarize_memories(user: dict = Depends(require_user_dep)):
    db, _ = _ctx()
    owner = user["username"]
    rows = db.all_memories(owner)
    if not rows:
        return {"ok": True, "summary": "No memories saved yet.", "count": 0}
    bullets = [f"- {r['text']}" for r in rows[:30]]
    return {
        "ok": True,
        "count": len(rows),
        "summary": "Saved memory profile:\n" + "\n".join(bullets),
    }


# ---------------- Project ZIP Workspace ----------------
class ProjectCreateRequest(BaseModel):
    name: str
    description: str = ""


class ProjectFileWriteRequest(BaseModel):
    path: str
    content: str


@router.get("/api/projects")
async def list_projects(user: dict = Depends(require_user_dep)):
    db, _ = _ctx()
    return {"projects": db.all_projects(user["username"])}


@router.post("/api/projects")
async def create_project(req: ProjectCreateRequest,
                         user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(400, "project name is required")
    pid = db.add_project(user["username"], name, req.description.strip())
    _project_dir(cfg, user["username"], pid)
    return {"id": pid, "name": name, "description": req.description.strip()}


@router.post("/api/projects/{pid}/upload-zip")
async def upload_project_zip(pid: int, file: UploadFile = File(...),
                             user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    owner = user["username"]
    proj = db.get_project(pid, owner)
    if not proj:
        raise HTTPException(404, "project not found")
    data = await file.read()
    if len(data) > _MAX_ZIP_BYTES:
        raise HTTPException(400, "ZIP exceeds 25 MB limit")

    pdir = _project_dir(cfg, owner, pid)
    extracted: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = info.filename.replace("\\", "/").lstrip("/")
                if not rel or ".." in Path(rel).parts:
                    continue
                target = _safe_project_file(pdir, rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src:
                    target.write_bytes(src.read())
                extracted.append(rel)
    except zipfile.BadZipFile:
        raise HTTPException(400, "invalid ZIP file")

    return {"ok": True, "project_id": pid, "files_extracted": len(extracted), "files": extracted[:200]}


@router.get("/api/projects/{pid}/files")
async def list_project_files(pid: int, user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    owner = user["username"]
    if not db.get_project(pid, owner):
        raise HTTPException(404, "project not found")
    pdir = _project_dir(cfg, owner, pid)
    files = [
        str(p.relative_to(pdir)).replace("\\", "/")
        for p in sorted(pdir.rglob("*"))
        if p.is_file()
    ]
    return {"project_id": pid, "files": files[:500]}


@router.get("/api/projects/{pid}/file")
async def read_project_file(pid: int, path: str,
                            user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    owner = user["username"]
    if not db.get_project(pid, owner):
        raise HTTPException(404, "project not found")
    pdir = _project_dir(cfg, owner, pid)
    target = _safe_project_file(pdir, path)
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "file not found")
    return {"path": path, "content": target.read_text(encoding="utf-8", errors="replace")}


@router.post("/api/projects/{pid}/file")
async def write_project_file(pid: int, req: ProjectFileWriteRequest,
                             user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    owner = user["username"]
    if not db.get_project(pid, owner):
        raise HTTPException(404, "project not found")
    pdir = _project_dir(cfg, owner, pid)
    target = _safe_project_file(pdir, req.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(req.content, encoding="utf-8")
    return {"ok": True, "path": req.path, "bytes": len(req.content.encode("utf-8"))}


@router.get("/api/projects/{pid}/download-zip")
async def download_project_zip(pid: int, user: dict = Depends(require_user_dep)):
    db, cfg = _ctx()
    owner = user["username"]
    proj = db.get_project(pid, owner)
    if not proj:
        raise HTTPException(404, "project not found")
    pdir = _project_dir(cfg, owner, pid)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(pdir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(pdir)).replace("\\", "/"))
    buf.seek(0)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in proj["name"])
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name or "project"}.zip"'},
    )


# ---------------- Custom Wallpaper Upload ----------------
@router.post("/api/ui/wallpaper")
async def upload_wallpaper(file: UploadFile = File(...),
                           user: dict = Depends(require_user_dep)):
    _, cfg = _ctx()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in _ALLOWED_IMG_EXT:
        raise HTTPException(400, "only .png, .jpg, .jpeg, .webp images are allowed")
    data = await file.read()
    if len(data) > _MAX_WALLPAPER_BYTES:
        raise HTTPException(400, "wallpaper exceeds 8 MB limit")
    wdir = cfg_mod.resolve_path(cfg, "uploads_dir") / "wallpapers"
    wdir.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4().hex[:12]}{ext}"
    (wdir / fname).write_bytes(data)
    return {"ok": True, "url": f"/api/ui/wallpaper/{fname}", "name": fname}


@router.get("/api/ui/wallpaper/{name}")
async def get_wallpaper(name: str):
    _, cfg = _ctx()
    safe = Path(name).name
    wpath = (cfg_mod.resolve_path(cfg, "uploads_dir") / "wallpapers" / safe).resolve()
    if not wpath.exists() or not wpath.is_file():
        raise HTTPException(404, "wallpaper not found")
    return FileResponse(wpath)
