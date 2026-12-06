import asyncio
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(r"C:\Users\Pankaj R\.gemini\antigravity\scratch\astra-agent\astra-agent")
sys.path.insert(0, str(ROOT))
os.environ["ASTRA_MOCK"] = "1"

import httpx
from app import main
from app.db import Database


async def main_test():
    tmp = tempfile.mkdtemp()
    main.db = Database(pathlib.Path(tmp) / "test.db")
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.post("/api/auth/setup", json={"username": "pankaj", "password": "password123"})
        assert r.status_code == 200 and r.json()["role"] == "owner", r.text
        tok = r.json()["token"]
        h = {"Authorization": "Bearer " + tok}

        r2 = await c.get("/api/auth/me", headers=h)
        assert r2.status_code == 200 and r2.json()["is_owner"] is True

        r3 = await c.post(
            "/api/owner/users",
            headers=h,
            json={"username": "mod1", "password": "password123", "role": "admin", "permissions": ["manage_users"]},
        )
        assert r3.status_code == 200, r3.text

        r4 = await c.post("/api/owner/recovery-key", headers=h)
        assert r4.status_code == 200, r4.text
        rkey = r4.json()["recovery_key"]

        r5 = await c.delete("/api/owner/users/1", headers=h)
        assert r5.status_code == 403, r5.text
        r6 = await c.patch("/api/owner/users/1", headers=h, json={"role": "free"})
        assert r6.status_code == 403, r6.text

        r7 = await c.post("/api/auth/owner-recover", json={"recovery_key": rkey, "new_password": "newpass123"})
        assert r7.status_code == 200, r7.text

        r8 = await c.get("/api/owner/overview", headers=h)
        assert r8.status_code == 200, r8.text
        r9 = await c.get("/api/owner/audit-logs", headers=h)
        assert r9.status_code == 200 and len(r9.json()["logs"]) >= 2, r9.text
    print("PHASE 1 VERIFIED OK")


if __name__ == "__main__":
    asyncio.run(main_test())
