"""Comprehensive end-to-end verification suite for Astra Super-AI."""
import asyncio
import io
import os
import pathlib
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(r"C:\Users\Pankaj R\.gemini\antigravity\scratch\astra-agent\astra-agent")
sys.path.insert(0, str(ROOT))
os.environ["ASTRA_MOCK"] = "1"

import httpx
from app import main
from app.db import Database
from app.agent.classifier import classify_task
from app.agent.router import route_request
from app.agent.specialists import SPECIALISTS
from app.memory import recall as memory_recall


async def run_all():
    print("STEP 0: init db", flush=True)
    tmp = tempfile.mkdtemp()
    main.db = Database(pathlib.Path(tmp) / "super_ai_test.db")
    # Also isolate workspace/uploads to tmp
    main._cfg["workspace_dir"] = str(pathlib.Path(tmp) / "workspace")
    main._cfg["uploads_dir"] = str(pathlib.Path(tmp) / "uploads")

    print("STEP 1: classifier & router", flush=True)
    c1 = classify_task("Write a Python FastAPI endpoint and debug SQL query", "reasoning")
    assert c1["intent"] == "coding" and c1["complexity"] == "high", c1
    r1 = route_request("2+2", main._cfg, ["fast", "smart"], response_mode="fast")
    assert r1["model_key"] == "fast", r1

    # 2. All 15 specialists registered
    assert len(SPECIALISTS) == 15, len(SPECIALISTS)

    # 3. Hybrid memory recall without embedding model
    main.db.add_memory("User prefers Python and FastAPI for backend services", [], owner="pankaj")
    hits = await memory_recall("FastAPI backend", main.db, None, None, 3, owner="pankaj")
    assert len(hits) == 1 and "FastAPI" in hits[0], hits

    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        # 4. Owner setup & immutable protection
        res = await c.post("/api/auth/setup", json={"username": "pankaj", "password": "password123"})
        assert res.status_code == 200 and res.json()["role"] == "owner", res.text
        owner_tok = res.json()["token"]
        oh = {"Authorization": "Bearer " + owner_tok}

        me = await c.get("/api/auth/me", headers=oh)
        assert me.status_code == 200 and me.json()["is_owner"] is True

        # Create admin, pro, free users
        u_adm = await c.post("/api/owner/users", headers=oh, json={
            "username": "admin1", "password": "password123", "role": "admin", "permissions": ["manage_users"]
        })
        assert u_adm.status_code == 200, u_adm.text
        u_pro = await c.post("/api/owner/users", headers=oh, json={
            "username": "pro1", "password": "password123", "role": "pro"
        })
        assert u_pro.status_code == 200, u_pro.text

        # Cannot delete or demote owner
        assert (await c.delete("/api/owner/users/1", headers=oh)).status_code == 403
        assert (await c.patch("/api/owner/users/1", headers=oh, json={"role": "free"})).status_code == 403

        # Admin1 cannot delete owner or create another admin
        adm_login = await c.post("/api/auth/login", json={"username": "admin1", "password": "password123"})
        ah = {"Authorization": "Bearer " + adm_login.json()["token"]}
        assert (await c.delete("/api/owner/users/1", headers=ah)).status_code == 403
        assert (await c.post("/api/owner/users", headers=ah, json={
            "username": "rogue", "password": "password123", "role": "admin"
        })).status_code == 403

        # Owner recovery
        rk = await c.post("/api/owner/recovery-key", headers=oh)
        assert rk.status_code == 200
        rec = await c.post("/api/auth/owner-recover", json={
            "recovery_key": rk.json()["recovery_key"], "new_password": "password456"
        })
        assert rec.status_code == 200
        owner_login2 = await c.post("/api/auth/login", json={"username": "pankaj", "password": "password456"})
        assert owner_login2.status_code == 200
        oh = {"Authorization": "Bearer " + owner_login2.json()["token"]}

        # 5. Providers Hub
        provs = await c.get("/api/providers", headers=oh)
        assert provs.status_code == 200 and len(provs.json()["providers"]) >= 5
        up = await c.post("/api/owner/providers", headers=oh, json={
            "id": "custom1", "name": "Custom OpenAI", "kind": "openai_compat",
            "base_url": "https://example.com/v1", "api_key": "sk-secret-test", "default_model": "gpt-4o"
        })
        assert up.status_code == 200 and "api_key_enc" not in up.json()["provider"]

        # 6. 15 Agents & Orchestrator
        ag = await c.get("/api/agents", headers=oh)
        assert ag.status_code == 200 and len(ag.json()["agents"]) == 15
        orch = await c.post("/api/orchestrate", headers=oh, json={
            "prompt": "Research AI safety and write a Python security check"
        })
        assert orch.status_code == 200 and len(orch.json()["specialist_results"]) >= 2

        # 7. Memory CRUD
        mems = await c.get("/api/memory", headers=oh)
        assert mems.status_code == 200 and len(mems.json()["memories"]) >= 1
        mid = mems.json()["memories"][0]["id"]
        m_upd = await c.put(f"/api/memory/{mid}", headers=oh, json={"text": "Updated memory: FastAPI + SQLite WAL"})
        assert m_upd.status_code == 200
        m_sum = await c.post("/api/memory/summarize", headers=oh)
        assert m_sum.status_code == 200 and m_sum.json()["count"] >= 1

        # 8. Project ZIP Workspace (upload, list, read, edit, download)
        pr = await c.post("/api/projects", headers=oh, json={"name": "demo_app", "description": "Test ZIP"})
        assert pr.status_code == 200
        pid = pr.json()["id"]
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("main.py", "print('hello')\n")
            zf.writestr("../evil.txt", "should_be_skipped")
        zbuf.seek(0)
        uz = await c.post(f"/api/projects/{pid}/upload-zip", headers=oh,
                          files={"file": ("proj.zip", zbuf.getvalue(), "application/zip")})
        assert uz.status_code == 200 and "main.py" in uz.json()["files"]
        assert not any("evil.txt" in f for f in uz.json()["files"])
        wr = await c.post(f"/api/projects/{pid}/file", headers=oh,
                          json={"path": "main.py", "content": "print('upgraded')\n"})
        assert wr.status_code == 200
        dl = await c.get(f"/api/projects/{pid}/download-zip", headers=oh)
        assert dl.status_code == 200 and len(dl.content) > 20

        # 9. Feature flags, audit logs, DB stats, UI assets, existing chat
        ov = await c.get("/api/owner/overview", headers=oh)
        assert ov.status_code == 200
        assert (await c.get("/api/owner/audit-logs", headers=oh)).status_code == 200
        assert (await c.get("/api/owner/db/tables", headers=oh)).status_code == 200
        assert (await c.get("/app")).status_code == 200
        assert (await c.get("/static/wallpapers.js")).status_code == 200
        assert (await c.get("/static/super_ai.js")).status_code == 200
        assert (await c.get("/static/super_ai.css")).status_code == 200

        # Existing session + SSE chat
        sess = await c.post("/api/sessions", headers=oh)
        assert sess.status_code == 200
        sid = sess.json()["id"]
        chat = await c.post(f"/api/sessions/{sid}/chat", headers=oh, json={"message": "hello"})
        assert chat.status_code == 200 and "hello" in chat.text.lower() or "astra" in chat.text.lower()

    print("ALL 6 PHASES VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    import faulthandler
    faulthandler.dump_traceback_later(15, repeat=True)
    asyncio.run(run_all())
