"""Astra Agent — WhatsApp bridge (two-way chat on your WhatsApp Business number).

This is a small FastAPI server that receives WhatsApp messages via the official
Meta Cloud API webhook, runs them through Astra, and replies.

PREREQUISITE: the whatsapp_send tool setup (WHATSAPP_TOKEN + WHATSAPP_PHONE_NUMBER_ID)
— see INTEGRATIONS.md → WhatsApp.

Setup:
  1. setx WHATSAPP_VERIFY_TOKEN "any-secret-string-you-choose"
  2. setx ASTRA_TELEGRAM_USERNAME / PASSWORD equivalent for WhatsApp:
     setx ASTRA_WHATSAPP_ASTRA_USER "your-astra-username"
     setx ASTRA_WHATSAPP_ASTRA_PASSWORD "your-astra-password"
  3. Run:  python scripts/whatsapp_bridge.py      (port 8081)
  4. Expose it to the internet over HTTPS (required by Meta):
       cloudflared tunnel --url http://127.0.0.1:8081
     → copy the https://...trycloudflare.com URL
  5. In developers.facebook.com → your app → WhatsApp → Configuration:
       Callback URL = https://your-url/webhook
       Verify token = your WHATSAPP_VERIFY_TOKEN
     and Subscribe to the "messages" field.
  6. Message your WhatsApp Business number — Astra replies.

Runs alongside the main Astra server (start.bat + whatsapp_bridge.bat).
"""
import asyncio
import json
import os
import sys
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.tools.whatsapp import send_whatsapp_message  # noqa: E402

app = FastAPI(title="Astra WhatsApp bridge")

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_PATH = ROOT / "data" / "whatsapp_sessions.json"

_astra_url = os.environ.get("ASTRA_URL", "http://127.0.0.1:8000")
_username = os.environ.get("ASTRA_WHATSAPP_ASTRA_USER", "").strip()
_password = os.environ.get("ASTRA_WHATSAPP_ASTRA_PASSWORD", "").strip()
_bearer: dict = {"token": None}
_sessions: dict = {}
if SESSIONS_PATH.exists():
    try:
        _sessions = json.loads(SESSIONS_PATH.read_text())
    except Exception:
        pass


def _save_sessions() -> None:
    SESSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SESSIONS_PATH.write_text(json.dumps(_sessions))


async def _astra_login() -> None:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{_astra_url}/api/auth/login",
                         json={"username": _username, "password": _password})
        if r.status_code != 200:
            raise RuntimeError(f"Astra login failed: {r.text[:200]}")
        _bearer["token"] = r.json()["token"]


async def _astra_request(method: str, path: str, **kw) -> httpx.Response:
    if _bearer["token"] is None:
        await _astra_login()
    async with httpx.AsyncClient(timeout=600) as c:
        return await c.request(method, f"{_astra_url}{path}",
                               headers={"Authorization": f"Bearer {_bearer['token']}"},
                               **kw)


async def _astra_chat(phone: str, text: str) -> str:
    sid = _sessions.get(phone)
    if not sid:
        r = await _astra_request("POST", "/api/sessions")
        if r.status_code != 200:
            raise RuntimeError(f"session creation failed: {r.text[:200]}")
        sid = r.json()["id"]
        _sessions[phone] = sid
        _save_sessions()
    r = await _astra_request("POST", f"/api/sessions/{sid}/chat",
                             json={"message": text, "model": "auto"})
    if r.status_code == 401:
        _bearer["token"] = None
        return await _astra_chat(phone, text)
    if r.status_code != 200:
        raise RuntimeError(f"Astra chat failed ({r.status_code})")
    parts: list[str] = []
    buffer = ""
    async for chunk in r.aiter_text():
        buffer += chunk
        while "\n\n" in buffer:
            line, buffer = buffer.split("\n\n", 1)
            if not line.startswith("data: "):
                continue
            try:
                evt = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if evt.get("type") == "token":
                parts.append(evt.get("data", ""))
            elif evt.get("type") == "done":
                content = evt.get("data", {}).get("content")
                if content and not parts:
                    parts.append(content)
            elif evt.get("type") == "error":
                raise RuntimeError(evt.get("data", {}).get("message", "Astra error"))
    answer = "".join(parts).strip()
    return answer or "(no answer)"


@app.get("/webhook")
async def verify_webhook(request: Request):
    """Meta calls this with hub.mode=subscribe when you configure the webhook."""
    params = request.query_params
    verify_token = os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()
    if not verify_token:
        return PlainTextResponse("WHATSAPP_VERIFY_TOKEN not set on the server", 500)
    if (params.get("hub.mode") == "subscribe"
            and params.get("hub.verify_token") == verify_token):
        return PlainTextResponse(params.get("hub.challenge", ""))
    return PlainTextResponse("verification failed", 403)


@app.post("/webhook")
async def receive_webhook(request: Request):
    """Meta delivers inbound WhatsApp messages here."""
    body = await request.json()
    entries = body.get("entry") or []
    replies: list[str] = []
    for entry in entries:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                if msg.get("type") != "text":
                    continue
                sender = str(msg.get("from", ""))
                text = str((msg.get("text") or {}).get("body", "")).strip()
                if not sender or not text:
                    continue
                try:
                    if text.lower() in ("/new", "/reset"):
                        _sessions.pop(sender, None)
                        _save_sessions()
                        reply = "Fresh chat started ✦"
                    else:
                        reply = await _astra_chat(sender, text)
                    await send_whatsapp_message(sender, reply[:3800])
                    replies.append(sender)
                except Exception as e:
                    try:
                        await send_whatsapp_message(
                            sender, f"⚠ Astra error: {type(e).__name__}: {str(e)[:250]}")
                    except Exception:
                        pass
    return JSONResponse({"ok": True, "replied": replies})


@app.get("/")
async def index():
    return {"service": "Astra WhatsApp bridge",
            "astra": _astra_url,
            "sessions": len(_sessions),
            "configured": bool(os.environ.get("WHATSAPP_TOKEN"))}


if __name__ == "__main__":
    import uvicorn
    if not _username or not _password:
        print("[X] Missing config:")
        if not _username:
            print("  - ASTRA_WHATSAPP_ASTRA_USER (your Astra username)")
        if not _password:
            print("  - ASTRA_WHATSAPP_ASTRA_PASSWORD (your Astra password)")
        print("See INTEGRATIONS.md → WhatsApp for the full setup.")
        sys.exit(1)
    print("✦ Astra WhatsApp bridge on http://0.0.0.0:8081")
    print("  expose with:  cloudflared tunnel --url http://127.0.0.1:8081")
    uvicorn.run(app, host="0.0.0.0", port=8081)
