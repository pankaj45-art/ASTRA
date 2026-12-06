# 🔌 Astra Agent — App Integrations Guide

*"Is Astra connected to everything?" — Now it's connected to a lot. Here's the
complete picture: what's live, how to turn each one on, and what can't work.*

---

## ✅ Connected now — 15 integrations

| Integration | What Astra can do | Cost | Setup |
|---|---|---|---|
| ▶️ **YouTube search** | Find videos with links & channels | Free, no key | Works out of the box |
| 📝 **YouTube transcripts** | Read a video's captions, summarize, answer questions | Free, no key | Works out of the box |
| 🌤 **Weather** | Live weather for any city (default: Chennai) | Free, no key | Works out of the box |
| 🎵 **Spotify search** | Search tracks/artists/albums + 30s previews | Free API | 2 min: `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET` env vars (see below) |
| 🗺 **Maps & routes** | Find any place's location; driving distance & time between two places (OpenStreetMap + OSRM) | Free, no key | Works out of the box |
| 🏏 **Cricket scores** | Live score headlines (news fallback); structured scores with a free cricketdata.org key (`CRICKETDATA_API_KEY`) | Free | Works out of the box (fallback) |
| 📍 **Local places** | "Shops near Velachery" / "cafes near T Nagar" — real venues with distances from live OpenStreetMap data | Free, no key | Works out of the box |
| 📧 **Gmail** | List/search/read your emails; SEND email as you (with your confirmation) | Free Google API | 5 min: `python scripts/google_auth.py` |
| 📅 **Google Calendar** | See upcoming events; create events (with your confirmation) | Free Google API | Same script as Gmail |
| 🎧 **Spotify playback** | Play/pause/resume/skip music on YOUR account | Free API (Premium needed for playback — Spotify's rule) | 3 min: `python scripts/spotify_auth.py` |
| 💬 **Telegram** | Chat with Astra from your phone — full agent, all tools | Free | 5 min: @BotFather token + `telegram_bridge.bat` |
| 💬 **WhatsApp** | Send messages AND run a full two-way chat bot on an official WhatsApp Business number | Free tier (~1,000 conversations/mo) | ~10 min: Meta Business app + `whatsapp_bridge.bat` (see below) |
| 📸 **Instagram** | Publish posts, read & reply to comments on your business/creator account | Free (official Graph API) | ~5 min: `python scripts/instagram_auth.py` |
| 🎬 **OTT (Netflix/Hotstar/Prime)** | Find which platform streams any movie/series in India + what's trending | Free (TMDb key, 2 min) | `TMDB_API_KEY` env var (see below) |

**Try in chat:** *"weather in Mumbai"* · *"how far is Chennai from Pondicherry?"* ·
*"live cricket score"* · *"summarize this YouTube video: <link>"* ·
*"play Arijit Singh on Spotify"* · *"any emails from my boss?"* ·
*"what's on my calendar tomorrow?"* · *"where can I watch RRR?"* ·
*"send a WhatsApp message to Priya: meeting moved to 4pm"* ·
*"publish my sunset photo to Instagram with caption 'Marina Beach 🌅'"*

---

## Quick setup walkthroughs

### 🎵 Spotify search (2 min, no Premium needed)
1. https://developer.spotify.com/dashboard → Create app
2. Copy **Client ID** and **Client Secret**
3. Windows: `setx SPOTIFY_CLIENT_ID "…"` and `setx SPOTIFY_CLIENT_SECRET "…"`, then restart Astra

### 🎧 Spotify playback (3 min, needs Premium + Spotify open on a device)
1. Same dashboard app → add Redirect URI `http://127.0.0.1:8787/callback`
2. Run `python scripts/spotify_auth.py` → approve in browser
3. Restart Astra. Play music via: *"play <song/artist>"*, *"pause"*, *"skip"*

### 📧 Gmail + 📅 Calendar (5 min)
1. https://console.cloud.google.com → project → enable **Gmail API** + **Calendar API**
2. OAuth consent screen (External, add yourself as test user)
3. Credentials → OAuth client ID → **Desktop app** → redirect URI `http://localhost:8080/`
4. Run `python scripts/google_auth.py` → approve in browser → restart Astra

### 💬 Telegram (5 min)
1. In Telegram: message **@BotFather** → `/newbot` → copy the token
2. `setx TELEGRAM_BOT_TOKEN "…"` · `setx ASTRA_TELEGRAM_USERNAME "…"` · `setx ASTRA_TELEGRAM_PASSWORD "…"`
3. Run `telegram_bridge.bat` (keep it open next to Astra)
4. Chat with your bot from anywhere — `/new` starts a fresh chat

> 🔒 Security: the Telegram bridge uses YOUR Astra account, so anyone who finds
> your bot chats as you. Share it only with people you trust.

### 💬 WhatsApp (official — ~10 min, no ban risk)
This uses Meta's **WhatsApp Business Cloud API** — the same official API real
businesses use. Free tier: ~1,000 conversations/month.
1. https://business.facebook.com → create a Business Manager
2. https://developers.facebook.com → Create App (type: Business) → add the
   **WhatsApp** product → this gives you a test phone number (your personal
   number stays untouched — WhatsApp reserves it, that's Meta's rule)
3. Copy the **Access Token** and **Phone Number ID**, then:
   `setx WHATSAPP_TOKEN "…"` · `setx WHATSAPP_PHONE_NUMBER_ID "…"`
4. To RECEIVE messages too (two-way chat):
   `setx WHATSAPP_VERIFY_TOKEN "any-secret"` · `setx ASTRA_WHATSAPP_ASTRA_USER "…"`
   · `setx ASTRA_WHATSAPP_ASTRA_PASSWORD "…"`
5. Run `whatsapp_bridge.bat` + expose it: `cloudflared tunnel --url http://127.0.0.1:8081`
6. In the Meta app → WhatsApp → Configuration: Callback URL = your cloudflared
   URL + `/webhook`, Verify token = your secret. Subscribe to `messages`.
7. Message your business number — Astra replies. In chat you can also send
   messages with the `whatsapp_send` tool (always with your confirmation).

### 📸 Instagram (official — ~5 min, business/creator account only)
1. In the Instagram app: switch to a **professional account** and link it to a
   Facebook Page (personal accounts can't be automated — Meta's rule)
2. developers.facebook.com → app → add Instagram product
3. `python scripts/instagram_auth.py` → approve in browser
4. Restart Astra: `instagram_publish`, `instagram_comments`, `instagram_reply`
   are live. DMs need Meta Business Verification (advanced access).

### 🎬 OTT (where-to-watch — 2 min)
1. https://www.themoviedb.org/signup → Settings → API → copy the API key
2. `setx TMDB_API_KEY "…"` → restart
3. Ask: *"where can I watch RRR?"* → Astra lists Netflix/Hotstar/ZEE5/Prime
   with links for India (region configurable via `TMDB_REGION`).
Playback control (pressing play inside Netflix) is DRM-locked — no API exists
anywhere, for anyone, and no legitimate product offers it.

---

## The principle: any free API becomes a tool

Each integration is one file in `app/tools/` (~100 lines): a name, a JSON
description, a `run()` function. The model discovers it and decides when to
use it. If a service offers an API, Astra can use it — see the 30-line template
at the end of this file.

---

## ⛔ Honest limits (what can't work)

| Service | Reality |
|---|---|
| **WhatsApp** | ✅ Connected via the OFFICIAL Business Cloud API — but only on a business number (Meta reserves personal numbers). |
| **Instagram** | ✅ Connected via the OFFICIAL Graph API — but only for business/creator accounts; personal accounts can't be automated (Meta's rule). |
| **Netflix / Hotstar** | ⚠️ Playback control: impossible (DRM, no API — for everyone). ✅ "Where can I watch X": fully supported via TMDb. |
| **Spotify playback** | Requires the account owner's OAuth + Premium — Spotify's rule, not ours. Search works free for everyone. ⚠️ |
| **Gmail sending** | Astra always asks for your confirmation before sending mail or creating events — safety by design. ⚠️ |

**The rule:** if it has an official API → Astra can integrate it. If it's a
closed platform that bans bots → it stays out, and that protects your users
too. This is the same line every legitimate AI product must follow.

---

## Adding a new integration (30-line template)

```python
# app/tools/my_app.py
from . import Tool, register
import httpx

@register(Tool(
    "my_app_action",
    "Description the model reads to decide when to use this tool.",
    {"type": "object",
     "properties": {"query": {"type": "string"}},
     "required": ["query"]},
))
class MyAppTool(Tool):
    async def run(self, args, ctx):
        query = str(args.get("query", ""))
        try:
            r = await httpx.AsyncClient().get(
                f"https://api.example.com/search?q={query}", timeout=15)
            r.raise_for_status()
            return r.json()["answer"]
        except Exception as e:
            return f"ToolError: {type(e).__name__}: {e}"   # graceful failure
```

Then register it in `app/tools/__init__.py` — done. Restart Astra and the model
starts using it.
