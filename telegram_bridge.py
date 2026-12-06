"""Astra Agent — Telegram bridge: talk to Astra from your phone.

Setup (5 min, free):
  1. In Telegram, message @BotFather → /newbot → copy the bot token
  2. Configure environment variables:

     Windows (setx) / Linux (export):
       TELEGRAM_BOT_TOKEN          your token from BotFather
       ASTRA_URL                   http://127.0.0.1:8000   (your Astra)
       ASTRA_TELEGRAM_USERNAME     an Astra account username
       ASTRA_TELEGRAM_PASSWORD     its password

  3. Run:  python scripts/telegram_bridge.py
     (keep it running next to Astra — see telegram_bridge.bat)

Then open Telegram, find your bot, and chat. Commands:
  /help  show help        /new  start a fresh chat

Your Astra account's chats are used for the Telegram conversations (they show
up in the web UI too). Only YOU should add the bot — anyone who finds your
bot would otherwise be chatting through your account.
"""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_PATH = ROOT / "data" / "telegram_sessions.json"
TELEGRAM = os.environ.get("ASTRA_TELEGRAM_API", "https://api.telegram.org")
MAX_MSG = 4000  # Telegram's limit is 4096


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


class TelegramBridge:
    def __init__(self):
        self.token = _env("TELEGRAM_BOT_TOKEN")
        self.astra_url = _env("ASTRA_URL") or "http://127.0.0.1:8000"
        self.username = _env("ASTRA_TELEGRAM_USERNAME")
        self.password = _env("ASTRA_TELEGRAM_PASSWORD")
        self.bearer: str | None = None
        self.sessions: dict = {}
        self.offset = 0
        if SESSIONS_PATH.exists():
            try:
                self.sessions = json.loads(SESSIONS_PATH.read_text())
            except Exception:
                pass

    def _save_sessions(self) -> None:
        SESSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SESSIONS_PATH.write_text(json.dumps(self.sessions))

    # ---------------- telegram primitives ----------------
    async def _tg(self, method: str, **params) -> dict:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{TELEGRAM}/bot{self.token}/{method}", json=params)
            r.raise_for_status()
            return r.json()

    async def reply(self, chat_id: int, text: str) -> None:
        text = text.strip()[:MAX_MSG]
        if not text:
            text = "(empty answer)"
        await self._tg("sendMessage", chat_id=chat_id, text=text)

    # ---------------- astra primitives ----------------
    async def _astra_login(self) -> None:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{self.astra_url}/api/auth/login",
                             json={"username": self.username,
                                   "password": self.password})
            if r.status_code != 200:
                raise RuntimeError(f"Astra login failed: {r.text[:200]}")
            self.bearer = r.json()["token"]

    async def _astra(self, method: str, path: str, **kw) -> httpx.Response:
        if self.bearer is None:
            await self._astra_login()
        headers = {"Authorization": f"Bearer {self.bearer}"}
        async with httpx.AsyncClient(timeout=600) as c:
            return await c.request(method, f"{self.astra_url}{path}",
                                   headers=headers, **kw)

    async def _astra_session(self, chat_id: str) -> str:
        sid = self.sessions.get(chat_id)
        if sid:
            return sid
        r = await self._astra("POST", "/api/sessions")
        if r.status_code != 200:
            raise RuntimeError(f"Astra session creation failed: {r.text[:200]}")
        sid = r.json()["id"]
        self.sessions[chat_id] = sid
        self._save_sessions()
        return sid

    async def ask(self, chat_id: str, text: str) -> str:
        sid = await self._astra_session(chat_id)
        r = await self._astra("POST", f"/api/sessions/{sid}/chat",
                              json={"message": text, "model": "auto"})
        if r.status_code != 200:
            if r.status_code == 401:  # token expired → re-login once
                self.bearer = None
                sid = await self._astra_session(chat_id)
                r = await self._astra("POST", f"/api/sessions/{sid}/chat",
                                      json={"message": text, "model": "auto"})
            else:
                raise RuntimeError(f"Astra chat failed ({r.status_code}): {r.text[:200]}")
        answer_parts: list[str] = []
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
                    answer_parts.append(evt.get("data", ""))
                elif evt.get("type") == "done":
                    content = evt.get("data", {}).get("content")
                    if content and not answer_parts:
                        answer_parts.append(content)
                elif evt.get("type") == "error":
                    raise RuntimeError(evt.get("data", {}).get("message", "Astra error"))
        answer = "".join(answer_parts).strip()
        return answer or "(no answer)"

    # ---------------- main loop ----------------
    async def run(self) -> None:
        while True:
            try:
                result = await self._tg("getUpdates",
                                        offset=self.offset, timeout=25)
                for upd in result.get("result") or []:
                    self.offset = max(self.offset, int(upd["update_id"]) + 1)
                    msg = upd.get("message") or {}
                    text = (msg.get("text") or "").strip()
                    chat_id = str((msg.get("chat") or {}).get("id", ""))
                    if not text or not chat_id:
                        continue
                    await self._handle(chat_id, text)
            except httpx.HTTPError as e:
                print(f"[!] network error: {type(e).__name__}: {e} — retrying in 10s")
                await asyncio.sleep(10)
            except Exception as e:
                print(f"[!] error: {type(e).__name__}: {e}")
                await asyncio.sleep(5)

    async def _handle(self, chat_id: str, text: str) -> None:
        low = text.lower()
        if low in ("/start", "/help"):
            await self.reply(chat_id,
                "✦ Astra at your service!\n\n"
                "Just type anything — questions, tasks, weather, YouTube, "
                "documents… everything the web version can do.\n\n"
                "/new — start a fresh chat")
            return
        if low == "/new":
            self.sessions.pop(chat_id, None)
            self._save_sessions()
            await self.reply(chat_id, "Fresh chat started ✦")
            return
        await self._tg("sendChatAction", chat_id=chat_id, action="typing")
        try:
            answer = await self.ask(chat_id, text)
            await self.reply(chat_id, answer)
        except Exception as e:
            await self.reply(chat_id, f"⚠ Astra error: {type(e).__name__}: {str(e)[:300]}")


async def main() -> None:
    bridge = TelegramBridge()
    missing = []
    if not bridge.token:
        missing.append("TELEGRAM_BOT_TOKEN (from @BotFather)")
    if not bridge.username or not bridge.password:
        missing.append("ASTRA_TELEGRAM_USERNAME / ASTRA_TELEGRAM_PASSWORD")
    if missing:
        print("[X] Missing configuration:\n  - " + "\n  - ".join(missing))
        print("\nSee the instructions at the top of this file, or README.md → Telegram.")
        sys.exit(1)

    print("✦ Telegram bridge starting…")
    me = await bridge._tg("getMe")
    print(f"   bot: @{me.get('result', {}).get('username')}  →  Astra at {bridge.astra_url}")
    print("   (keep this window open; Ctrl+C to stop)")
    await bridge.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBye ✦")
