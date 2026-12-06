---
title: Astra Agent
emoji: ✦
colorFrom: indigo
colorTo: blue
sdk: gradio
app_port: 7860
pinned: false
---

# ✦ Astra Agent

**Your private AI agent — 100% local, zero API cost, fits in 20 GB.**

Astra is a ChatGPT/Perplexity-style agent that runs entirely on your own computer.
It chats, searches the live web with citations, reads your documents, sees images,
talks out loud, runs multi-step tasks on its own — and connects to your favourite
apps. All on your own hardware. Your data never leaves.

| | |
|---|---|
| **Brain** | Llama 3.1 8B (smart) + Llama 3.2 3B (fast) + Qwen 2.5 Coder 7B (optional) |
| **GPT-4-class upgrade** | Built-in cloud bridge: plug in any OpenAI-compatible API (GPT-4o/5, Groq, DeepSeek…) — see GPT4_UPGRADE_GUIDE.md |
| **Storage used** | ~10.6 GB default, ~15.3 GB with coder model — under your 20 GB budget |
| **Hardware** | NVIDIA GPU with 8 GB+ VRAM (e.g. RTX 3060/4060) recommended; CPU-only works too (slower) |
| **Cost** | ₹0/month forever. Everything is free and local. |
| **Privacy** | Your chats never leave your machine. |

## Quick start (Windows)

1. Double-click **`setup.bat`** — it installs Python packages, Ollama, and downloads
   the AI models (one time, ~15–45 min depending on your internet).
2. Double-click **`start.bat`** — your browser opens Astra at `http://localhost:8000`.
3. Chat, search, code, remember.

**macOS / Linux:** run `./setup.sh` then `./start.sh`.

**Want the GPT-4-class brain first?** Run `setup_groq.bat` after a free sign-up at
console.groq.com — Astra is already pre-configured; it just needs the key.

**First run:** Astra asks you to create an admin account. Then add family/friends in
⚙ Settings → 👑 Admin — they can log in from any device on your Wi-Fi.

**Try a task:** click 🎯 New task in the sidebar, give Astra a goal, and watch it plan → research → report in the Tasks panel.

## The website

Astra ships with a **public website built in**:
- **`/`** — the homepage: what Astra does, features, integrations, FAQ, and a
  "Launch Astra" button (edit `app/ui/landing.html` to customise)
- **`/app`** — the chat application (login → chat)
- 📱 **Installable as a phone app** (PWA): open Astra on a phone → "Add to Home Screen"
- 🌍 **Share with anyone in one click**: keep Astra running, double-click
  `share.bat` → free public https URL (Cloudflare tunnel, no signup)
- ☁️ **24/7 with the laptop OFF**: deploy Astra to a free always-on server —
  no credit card, no terminal needed (Render free tier via browser, or Oracle
  Always Free). Quick card: **24_7_SETUP.md** · full details: DEPLOYMENT_GUIDE.md

## What Astra can do

- 💬 **Chat** — multi-session conversations, like ChatGPT's sidebar
- 🎤 **Voice mode** — talk to Astra with your mic; it speaks its answers out loud (Whisper + piper neural voices, fully offline)
- 📚 **Document Q&A** — upload PDFs, Word docs, text files; Astra answers questions across all of them with sources (private, local RAG)
- 🖼 **Vision** — attach a photo, screenshot or diagram; Astra sees it, describes it, and answers questions about it (moondream vision model)
- 🌐 **Live web search with citations** — like Perplexity, free via DuckDuckGo
- 📰 News search, 📚 Wikipedia, 🔗 read any web page
- 🧮 Exact math (calculator tool), 🕐 date/time in any timezone
- 🐍 **Write and run Python code** in a sandbox
- 📁 Read/write/list files in its own workspace folder
- 🧠 **Long-term memory** — say "remember that I live in Chennai" and it recalls it weeks later
- ⏰ **Reminders (v3.0)** — "remind me in 30 minutes to call the plumber"; Astra tells you when it's due
- 💱 **Unit & currency converter (v3.0)** — "10 km to miles", "100 usd to inr" (live rates), "30 c to f"
- 📷 **Cloud vision (v3.0)** — photo understanding works even without a GPU (Groq vision model)
- ⚡ **Instant replies (v3.0)** — greetings, thanks, dates and memory questions answer instantly, no cloud needed
- ⚡ **Built for speed** — simple questions hit a 4-tool fast lane on the 3B brain (~89%
  less thinking overhead); all three models are pre-warmed at startup and kept hot;
  memory+document recall share ONE embedding per question (trivial messages skip it);
  per-model history windows and answer caps keep turns snappy
- 🎯 **Autonomous tasks** — give Astra a goal ("research X and write a report"); it plans
  the steps, works through them with its tools, and delivers a finished report saved to
  its workspace — all in the background while you keep chatting
- 👥 **Multi-user accounts** — logins with secure hashed passwords; every user gets their
  own chats, memories, documents and tasks. First run = create your admin account.
- 📍 **Local places** — "stationery shops near Velachery", "cafes near T Nagar":
  real shops with distances from live OpenStreetMap data (free, keyless)
- 🔌 **App integrations (15!)** — YouTube, weather, maps & routes, cricket, Spotify
  (search + playback), Gmail, Google Calendar, Telegram AND WhatsApp bridges, an
  official Instagram connector (post + comments), and OTT "where to watch" lookup
  (Netflix/Hotstar/Prime for India). Setup guides for each in INTEGRATIONS.md
- 🛡 **Production-ready** — rate limiting + login brute-force protection, content safety
  filter, security headers, one-command backups, Docker/systemd/Caddy deployment files
- ☁️ **GPT-4-class cloud brain — pre-configured for Groq's FREE tier** (Llama 3.3 70B,
  no credit card, ~1,000 requests/day): hybrid routing keeps local models free &
  private while hard questions go to the 70B automatically. Just run
  `setup_groq.bat` with a free key from console.groq.com. Also works with OpenAI
  GPT-4o/GPT-5, DeepSeek, OpenRouter or any OpenAI-compatible API.

## Folder map

```
astra-agent/
├── config.json          ← all settings (models, routing, prompts, budget)
├── setup.bat / .sh      ← one-time installer (models download here)
├── start.bat / .sh      ← launches the app
├── start.py             ← reliable launcher (self-checks + kills old servers)
├── backup.bat           ← one-click backup
├── setup_groq.bat / .sh ← 2-minute setup for the FREE GPT-4-class Groq brain
├── telegram_bridge.bat  ← chat with Astra from your phone (Telegram)
├── whatsapp_bridge.bat  ← two-way chat on WhatsApp Business (official API)
├── share.bat            ← public URL so ANYONE can open Astra (free tunnel)
├── check_cloud.bat      ← tests your cloud brain + auto-heals the model name
├── check_speed.bat      ← Speed Doctor: why is it slow, on THIS machine
├── check_spotify.bat    ← Spotify Doctor: the one definitive verdict
├── spotify_auth.bat     ← connect Spotify (auto-wipes old files)
├── reset_password.bat   ← forgot your password? fixes it
├── requirements.txt     ← small Python packages
├── 24_7_SETUP.md        ← the one-page "laptop off" card
├── scripts/
│   ├── setup_models.py  ← pulls models via Ollama, reports storage used
│   ├── backup.py        ← backups: DB snapshot + workspaces (+ --restore)
│   ├── server_setup.sh  ← one-command setup on a cloud server (24/7)
│   ├── google_auth.py   ← connect Gmail + Calendar
│   ├── spotify_auth.py  ← connect Spotify playback
│   ├── telegram_bridge.py / whatsapp_bridge.py
│   ├── check_cloud.py / check_speed.py / check_spotify.py
│   └── mock_openai.py   ← local fake OpenAI API for testing the cloud bridge
├── deploy/              ← Dockerfile, docker-compose, Caddyfile, systemd unit,
│                          Dockerfile.cloud + config.cloud.json (free hosting)
├── render.yaml          ← one-click Render blueprint
├── Dockerfile           ← Hugging Face Spaces edition (root copy)
│
│  Website:  /            = public homepage (app/ui/landing.html)
│            /app         = the chat application
├── app/
│   ├── main.py          ← FastAPI server (REST + SSE streaming + auth)
│   ├── auth.py          ← password hashing (PBKDF2) + session tokens
│   ├── safety.py        ← content safety filter
│   ├── ratelimit.py     ← sliding-window rate limiter
│   ├── provider.py      ← Ollama + cloud API integration (+ demo mode)
│   ├── db.py            ← SQLite: users, chats, memories, documents, goals
│   ├── memory.py        ← semantic memory recall
│   ├── knowledge.py     ← document Q&A: extract, chunk, embed, search
│   ├── vision.py        ← image understanding: resize, describe, question
│   ├── voice.py         ← speech-to-text + text-to-speech engines
│   ├── agent/
│   │   ├── core.py      ← the agent loop (think → act → observe)
│   │   ├── autonomy.py  ← autonomous tasks: plan → execute → report
│   │   └── router.py    ← picks fast/smart/coder/cloud per task
│   ├── tools/           ← 40 tools (search, math, code, files, memory, knowledge, local places,
│   │                      vision, YouTube, weather, maps, cricket, Gmail, Calendar,
│   │                      Spotify, WhatsApp, Instagram, OTT…)
│   └── ui/index.html    ← the chat interface (login, admin panel, chat, tasks)
└── data/                ← your chats (astra.db) + per-user workspaces
                            (reports land in data/workspace/<user>/reports/)
```

## The honest bit

Astra runs models of ~7–8 billion parameters locally. That is a genuinely capable
agent — but it is **not** GPT-4-class on your hardware. For the strongest answers
while staying at ₹0, Astra's cloud bridge routes hard questions to a free 70B model
(Groq), and `gpt-4o`/`gpt-5` APIs are one config line away. Full comparison and
upgrade paths: **GPT4_UPGRADE_GUIDE.md**.

## Demo mode (no Ollama needed)

Want to see the interface without installing anything? Run:

```
ASTRA_MOCK=1 python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

(Windows PowerShell: `$env:ASTRA_MOCK="1"` first.) Everything works except the
brain is a stand-in.

## Troubleshooting

- **"Ollama not running"** → open the Ollama app from your Start menu, then `start.bat`.
- **Missing models** → run `python scripts/setup_models.py` again.
- **Slow answers** → run `check_speed.bat` (Speed Doctor). No GPU? Run
  `setup_groq.bat` — the cloud brain answers in 1–2 seconds.
- **Cloud errors (tool_calls arguments/id/tool_call_id)** → Astra normalizes all
  three Groq strict rules automatically (v2.4+); `check_cloud.bat` auto-heals
  model names.
- **Spotify "blocked"** → `check_spotify.bat` gives the one definitive verdict
  (playback needs Premium; search + 30-second previews work free).
- **Forgot password** → `reset_password.bat`.
- **Want a bigger brain later?** → see the *Upgrades* section in GPT4_UPGRADE_GUIDE.md.

## Publish

Want to put Astra online for everyone? See **PUBLISH_CHECKLIST.md** —
hosting options (free Hugging Face Space included), an announcement kit,
and the legal/safety checklist. Astra is MIT-licensed (`LICENSE`).

## The guides

- **BUILD_GUIDE.md** — the complete engineering guide (architecture, storage budget, every phase)
- **ROADMAP.md** — the full journey and what comes next
- **DEPLOYMENT_GUIDE.md** — take Astra public (Tailscale / home server / cloud GPU / free hosting)
- **24_7_SETUP.md** — the one-page "laptop OFF" card
- **GPT4_UPGRADE_GUIDE.md** — honest paths to GPT-4-level quality
- **INTEGRATIONS.md** — app connections + how to add any app
- **PUBLIC_READINESS.md** — the honest go/no-go for public launch
- **WEBSITE_GUIDE.md** — the website + 24/7 access checklist
