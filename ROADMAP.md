# ✦ Astra Agent — Development Roadmap

*Your goal: an AI agent that can serve the public, built in stages. Zero API cost, 20 GB storage budget, one 8 GB GPU.*

---

## ✅ Phase 1 — Core Agent (DONE)
Chat · 13 tools · web search with citations · multi-session · model auto-routing · long-term memory · streaming UI
**Storage used: ~8.7 GB**

## ✅ Phase 2 — Voice Mode (DONE)
- 🎤 **Talk to Astra** — click the mic, speak, it transcribes (Whisper) and answers
- 🔊 **Astra talks back** — neural piper voice reads answers aloud (auto-play toggle)
- Fully offline. **Storage added: ~0.2 GB** (Whisper base.en 145 MB + piper voice 63 MB)

## ✅ Phase 3 — Document Q&A / RAG (DONE)
- Upload PDFs, Word docs, text files (⚙ → 📚 Knowledge) — parsed, chunked, embedded locally
- Astra answers questions across all documents, citing which document the answer came from
- Two new tools: `knowledge_search` + `knowledge_list`; auto-injects relevant passages every turn
- **Storage added: ~0 GB** (reuses nomic-embed-text)
- *What it unlocks for the public:* a private "chat with my documents" service

## ✅ Phase 4 — Vision (DONE)
- Attach photos, screenshots, diagrams with the 🖼 button; Astra auto-describes them and answers questions
- `vision_query` tool lets the agent re-examine images ("what does the sign say?", "is the chart trending up?")
- Images remembered across follow-up turns; stored locally in `data/uploads/`
- Uses the moondream vision model; swap to minicpm-v or qwen2.5vl in config for stronger OCR
- **Storage added: ~1.7 GB** (total ≈ 10.6 GB — still under budget)

## ✅ Phase 5 — Autonomous Task Mode (DONE)
- 🎯 **"New task"** — give Astra a goal; it plans 3–6 steps, executes each with its full toolbox, and writes a Markdown report
- Defensive plan parser with a smart fallback (a bad plan can never kill a task)
- **True background multitasking**: tasks run server-side while you keep chatting; GPU time is shared fairly
- Live progress: plan checklist, streaming step activity, tool cards, streaming report (SSE, survives reconnect)
- Reports auto-saved to `data/workspace/reports/`; stop/delete controls; restart-safe status
- **Storage added: 0 GB**

## ✅ Phase 6 — Multi-User & Accounts (DONE)
- 🔐 **Login system** — PBKDF2-hashed passwords + hashed session tokens; first run = create your admin account
- 🧍 **Per-user isolation** — separate chats, messages, memories, documents, images and tasks per user; cross-user access returns 404; old data auto-migrates to the first admin
- 👑 **Admin dashboard** — per-user usage stats, create/delete accounts, live GPU concurrency control (1–4) without restart
- 📁 **Per-user workspaces** — files and task reports live under `data/workspace/<username>/`
- 🏠 **Share on your Wi-Fi** — others connect from their phones via your PC's local IP
- **Storage added: 0 GB**

## ✅ Phase 7 — Public Deployment (DONE)
- 🚦 **Rate limiting** — sliding-window per visitor + strict login brute-force protection (429 + Retry-After), tunable live from the admin panel
- 🛡 **Content safety filter** — word-boundary blocklist on chat/task/memory input, extendable via config
- 🔒 **Security headers** — nosniff/referrer always; public mode adds clickjacking + robots protection
- 💾 **Backups** — transaction-safe DB snapshot + workspaces in one command (`scripts/backup.py`, `backup.bat`, `--restore`, auto-pruning)
- 🐳 **Hosting kit** — `deploy/`: Dockerfile, docker-compose (Ollama + GPU), Caddyfile (auto HTTPS), systemd unit
- 📖 **DEPLOYMENT_GUIDE.md** — three launch paths (Tailscale ₹0 / home+domain / cloud GPU) with honest cost tables and a hardening checklist
- **Storage added: 0 GB**

---

## ☁️ Bonus — GPT-4-class cloud bridge (BUILT, pre-configured for Groq FREE tier)
You asked whether Astra can reach GPT-4 level. The bridge is now live:
- **Pre-configured for Groq's free tier**: `llama-3.3-70b-versatile` (a real
  70B GPT-4-class model) at ₹0/month, no credit card — just run `setup_groq.bat`
  with a key from console.groq.com. Free limits 2026: ~1,000 requests/day,
  100K tokens/day, 30 req/min.
- Works with **any OpenAI-compatible API** (OpenAI GPT-4o/4.1/5, DeepSeek,
  OpenRouter…) — change `base_url` + model names in `config.json`
- Hybrid routing: local models stay free & private; the router auto-sends hard
  questions to the 70B (or you pick "Model: GPT-4 class ☁" in the dropdown)
- Works across ALL features: chat, tools, vision, autonomous tasks, embeddings
- Token usage shown under each answer
- **Storage added: 0 GB** · Tested end-to-end against a mock OpenAI API
  (`scripts/mock_openai.py`)
- Full cost/quality/hardware analysis: **GPT4_UPGRADE_GUIDE.md**

## ✅ Phase 8 — App Integrations: YouTube, Weather, Spotify (DONE)
- ▶️ **youtube_search** — find videos with links & channels (free, keyless)
- 📝 **youtube_transcript** — fetch a video's captions so Astra can summarize it (free, keyless)
- 🌤 **weather** — live current weather for any city via Open-Meteo (free, keyless)
- 🎵 **spotify_search** — tracks/artists/albums with links & 30s previews
  (Spotify client-credentials: free 2-min setup, no Premium needed)
- Graceful degradation built in: rate-limit retries, clear setup instructions
  when credentials are missing, friendly errors instead of crashes
- Full guide + "add any app" template + honest ToS limits: **INTEGRATIONS.md**
- **Storage added: 0 GB**

## ✅ Phase 9 — Full App Integrations (DONE)
- 🗺 **Maps** — geocode any place + driving distance/time between two places (OpenStreetMap + OSRM, free, keyless)
- 🏏 **Cricket** — live score headlines out of the box; structured scores with a free cricketdata.org key
- 📧 **Gmail** — search/read/send email as the user (official API, 5-min OAuth setup via scripts/google_auth.py; sending always asks for confirmation)
- 📅 **Google Calendar** — list upcoming events, create events (same OAuth)
- 🎧 **Spotify playback** — play/pause/resume/skip on the user's own account (PKCE OAuth via scripts/spotify_auth.py; Premium required by Spotify for playback)
- 💬 **Telegram bridge** — full Astra chat from your phone (scripts/telegram_bridge.py + telegram_bridge.bat; long-polling, session persistence, /new command)
- Every integration fails gracefully (retries, clear setup instructions, friendly errors)
- Full guide + honest ToS limits + 30-line "add any app" template: **INTEGRATIONS.md**
- **Storage added: 0 GB**

## ✅ Phase 10 — WhatsApp, Instagram & OTT (DONE)
- 💬 **WhatsApp** — OFFICIAL Meta Cloud API: `whatsapp_send` tool + a full
  two-way bridge (scripts/whatsapp_bridge.py: webhook verification, inbound
  messages → Astra → replies). Free tier ~1,000 conversations/month. No ban
  risk (official API); business number required (Meta's rule).
- 📸 **Instagram** — OFFICIAL Graph API for business/creator accounts:
  `instagram_publish` (photo + caption), `instagram_comments`,
  `instagram_reply` + browser OAuth setup (scripts/instagram_auth.py).
- 🎬 **OTT** — `ott_where_to_watch` (which platform streams any movie/series
  in India, with links) + `ott_trending`, via the official TMDb API.
  Playback control is DRM-impossible — documented honestly.
- All tested against faithful mocks of the Meta Graph API and TMDb,
  including the full WhatsApp webhook round-trip.
- **Storage added: 0 GB**

## 🏁 The roadmap is complete. What comes next?

**Engineering upgrades (in order of impact):**
1. **A real moderation model** for output filtering — the one place a paid/free-tier API earns its keep
2. **Bigger brain** — a 70B model on a 48GB cloud GPU ≈ near-frontier answers
3. **Mobile app / PWA** — install Astra on phones with push notifications
4. **RAG at scale** — vector DB (Chroma/Qdrant) when documents outgrow SQLite
5. **Tamil/multilingual** — multilingual Whisper `small` + a stronger multilingual chat model

**Business questions only you can answer:**
- Who are the first 100 users? What do they pay (nothing? ads? premium tiers)?
- Where does the GPU rent money come from at scale?

*Whatever comes next — Astra now has every layer a real AI product needs:
brain, voice, eyes, documents, autonomy, accounts, safety and operations. 🎉*

---

## Storage budget tracker

| Phase | Models | Total used | Free of 20 GB |
|---|---|---|---|
| 1. Core | 8.7 GB | 8.7 GB | 11.3 GB |
| 2. Voice | +0.2 GB | 8.9 GB | 11.1 GB |
| 3. RAG | +0 GB | 8.9 GB | 11.1 GB |
| 4. Vision | +1.7 GB | 10.6 GB | 9.4 GB |
| 5. Autonomy | +0 GB | 10.6 GB | 9.4 GB |
| 6. Multi-user | +0 GB | 10.6 GB | 9.4 GB |
| 7. Public deploy | +0 GB | 10.6 GB | 9.4 GB |

**Every phase stayed inside your 20 GB budget — all seven phases together
use ~10.6 GB, leaving 9.4 GB free.**

## What "satisfying the public" required — and how it was solved

1. **Bigger models for the hardest questions** → SOLVED locally up to 8B; the 70B cloud path is documented (DEPLOYMENT_GUIDE §7–8).
2. **Moderation & safety** → SOLVED with the built-in filter + clear upgrade path for a semantic moderator.
3. **Uptime & deployment** → SOLVED with Docker/systemd/Caddy + backup/restore + monitoring guide.
