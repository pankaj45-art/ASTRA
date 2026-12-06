# Astra Agent — The Complete Build Guide

*How to build a professional, multitasking, ChatGPT-style AI agent on your own PC — under a 20 GB storage budget, with zero API costs.*

---

## 1. The goal, honestly stated

You asked for an agent "as worthy as ChatGPT in every way possible". Here is the honest engineering picture:

| Capability | ChatGPT (cloud) | Astra (yours, 20 GB) |
|---|---|---|
| Reasoning quality | Frontier models, ~trillions of params, giant clusters | Llama 3.1 8B — strong, but not GPT-4-class |
| Multitasking / sessions | Many parallel conversations | Many conversations, queued turns, model routing |
| Live web search with citations | Yes (paid tiers) | **Yes — free forever** (DuckDuckGo) |
| Tools (math, code, files) | Yes | **Yes — 13 tools, fully local** |
| Memory across chats | Yes | **Yes — semantic long-term memory** |
| Streaming answers | Yes | **Yes** |
| Monthly cost | ₹1,999+ (Plus) | **₹0** |
| Privacy | Your data trains their models | **Nothing leaves your PC** |

**The rule of thumb:** inside 20 GB of storage on an 8 GB GPU, the best you can run is a **7–9B parameter model**. That gives you roughly 80–90% of everyday ChatGPT usefulness (questions, writing, coding help, research with tools) and maybe 60–70% on the hardest reasoning problems. This guide shows you exactly how to get there — and how to upgrade when you want more.

---

## 2. The 20 GB storage budget — exact accounting

Every byte is accounted for. Default install:

| Item | Size | Purpose |
|---|---|---|
| `llama3.1:8b-instruct-q4_K_M` | **4.9 GB** | Main brain — reasoning, research, writing |
| `llama3.2:3b-instruct-q4_K_M` | **2.0 GB** | Fast brain — instant replies to simple questions |
| `nomic-embed-text` | **0.3 GB** | Long-term memory embeddings |
| `moondream` (vision) | **1.7 GB** | Eyes — describes and answers questions about images |
| Whisper `base.en` (speech-to-text) | **0.15 GB** | Voice mode — hears you |
| Piper voice `lessac-medium` (speech) | **0.06 GB** | Voice mode — talks back |
| Ollama runtime | ~1.0 GB | Local model server (GPU-accelerated) |
| Python + packages + Astra code | ~0.5 GB | The agent itself |
| **Default total** | **≈ 10.6 GB** | ✅ 9 GB of budget left |

Optional upgrade — the coding specialist (recommended if you write code):

| `qwen2.5-coder:7b-instruct-q4_K_M` | **+4.7 GB** | Auto-routed for code tasks |
|---|---|---|
| **Total with coder** | **≈ 15.3 GB** | ✅ Still 4.7 GB under budget |

*Enable it anytime: set `"enabled": true` for `"coder"` in `config.json`, then re-run `python scripts/setup_models.py`.*

**Why Q4 quantization?** Models are stored at 4 bits per weight instead of 16. Quality loss is small (a few %), size drops 4×. This is the single trick that makes local AI fit your budget.

---

## 3. Architecture

```
┌──────────────────────────────  Your PC  ──────────────────────────────┐
│                                                                        │
│   Browser ──►  FastAPI server (app/main.py)  ◄── your chat UI          │
│                    │  REST + SSE streaming                             │
│                    ▼                                                    │
│            ┌───────────────────┐      ┌────────────────────────────┐  │
│            │  Agent Loop       │      │  Task Queue + Router       │  │
│            │  (think→act→      │      │  · session locks           │  │
│            │   observe→answer) │      │  · fast/smart/coder picker │  │
│            └──────┬────────────┘      │  · concurrency control     │  │
│                   │                   └────────────────────────────┘  │
│        ┌──────────┴───────────┐                                        │
│        ▼                      ▼                                        │
│  ┌─────────────┐      ┌──────────────────────┐                         │
│  │  Ollama     │      │  Tools (13)          │                         │
│  │  Llama 3.1  │      │  web_search, news,   │                         │
│  │  Llama 3.2  │      │  wikipedia, fetch,   │                         │
│  │  Qwen coder │      │  calculator, clock,  │                         │
│  │  nomic-embed│      │  files, code_exec,   │                         │
│  └─────────────┘      │  memory tools        │                         │
│        ▲              └──────────┬───────────┘                         │
│        │                         │                                     │
│  ┌─────┴──────────┐   ┌──────────▼───────────┐   ┌───────────────┐    │
│  │  GPU (VRAM)    │   │  SQLite DB           │   │  Internet     │    │
│  │  your RTX      │   │  chats · memories    │   │  DuckDuckGo,  │    │
│  └────────────────┘   └──────────────────────┘   │  Wikipedia   │    │
│                                                  └───────────────┘    │
└────────────────────────────────────────────────────────────────────────┘
```

**How a turn works (the agent loop):**
1. You send a message → the **router** picks a model (fast/smart/coder).
2. Astra recalls relevant **memories** about you and injects them into the prompt.
3. The model streams tokens. If it decides it needs help, it emits a **tool call**.
4. The tool executes (search the web, run code, read a file…), the result goes back to the model.
5. It streams its final answer **with citations** — or keeps using tools, up to 10 steps.

This is the same ReAct/tool-use pattern ChatGPT and Perplexity use, just local.

---

## 4. How multitasking works

"Multitasking like ChatGPT" has three layers, and Astra has all three:

1. **Multiple conversations** — open as many chats as you want in the sidebar; each keeps its own history, model preference, and title.
2. **A task queue** — if a turn is already running, the next one is queued and starts the instant the GPU is free. Your UI shows "queued — waiting for a free GPU slot…".
3. **Model routing** — trivial questions never wait behind hard ones: the tiny 3B model answers "what's the time?" in under a second while the 8B is mid-research.

**The honest physics:** one GPU with 8 GB VRAM runs one big model at a time. That's a hardware limit even ChatGPT-style services respect (they just own thousands of GPUs). If you later get 16–24 GB VRAM, raise `"concurrency": 2` in `config.json` to run two tasks truly in parallel.

---

## 5. The models — why these, and what else fits

| Model (Q4_K_M) | Size | Strengths | Verdict for your 20 GB |
|---|---|---|---|
| **Llama 3.1 8B Instruct** ✅ chosen | 4.9 GB | Best all-rounder, great tool use, multilingual | The default brain |
| **Llama 3.2 3B Instruct** ✅ chosen | 2.0 GB | Very fast, surprisingly smart for size | The speed model |
| **Qwen 2.5 Coder 7B** ✅ chosen | 4.7 GB | State-of-the-art small coding model | Optional coder specialist |
| Mistral 7B Instruct v0.3 | 4.4 GB | Strong writing, no native tool calling | Alternative to Llama 8B |
| Gemma 2 9B (Q4) | 5.8 GB | Great quality per GB | Best if you want max smarts in budget |
| Phi-4 14B (Q4) | 9.1 GB | Excellent reasoning, needs 14+ GB VRAM | Only with a bigger GPU |
| DeepSeek-R1-Distill-Qwen-7B | 4.7 GB | "Thinking out loud" reasoning | Fun swap for the coder slot |
| Llama 3.1 70B (Q4) | 40 GB | Frontier-adjacent | ❌ exceeds budget & VRAM |

*Any of these swap in by editing `config.json` + one `ollama pull` command — the agent adapts automatically.*

**Model notes for 8 GB VRAM:**
- The 8B + 3B + embed models together use ~7.2 GB VRAM when all loaded. Ollama unloads idle models automatically, so there's no thrash.
- If answers feel slow, set `num_ctx` context length via Ollama, or run the 3B as default.

---

## 6. The 40 tools (the agent's hands)

| Tool | What it does | Cost |
|---|---|---|
| `web_search` | Live web search with titles, URLs, snippets | Free (DuckDuckGo) |
| `news_search` | Latest headlines on a topic | Free |
| `wikipedia` | Article summaries for stable knowledge | Free |
| `fetch_page` | Reads any URL's text (follow-up to search) | Free |
| `calculator` | Exact arithmetic, safe expression evaluator | — |
| `clock` | Date/time, any timezone | — |
| `read_file` / `write_file` / `list_files` | Workspace file management (sandboxed to `data/workspace`) | — |
| `code_exec` | Runs Python in an isolated subprocess, 30 s timeout | — |
| `memory_save` / `memory_search` / `memory_list` | Permanent facts about you | — |
| `knowledge_search` / `knowledge_list` | Answer from your uploaded documents | — |
| `vision_query` | Ask detailed questions about an attached image | — |
| `youtube_search` | Find YouTube videos with links | Free (DuckDuckGo videos) |
| `youtube_transcript` | Fetch a video's captions for summarising | Free (youtube-transcript-api) |
| `weather` | Live current weather, any city | Free (Open-Meteo) |
| `spotify_search` | Search tracks/artists/albums | Free API (client credentials) |
| `geocode` / `travel_route` | Find places; driving distance/time | Free (OpenStreetMap/OSRM) |
| `places_near` | Real shops/venues near a location with distances | Free (OpenStreetMap/Overpass) |
| `cricket_live` | Live cricket score headlines (API optional) | Free (news fallback) |
| `gmail_search` / `gmail_read` / `gmail_send` | Read & send the user's email | Free Google API (OAuth setup) |
| `calendar_today` / `calendar_create` | View & add Google Calendar events | Free Google API (OAuth setup) |
| `spotify_play` / `pause` / `resume` / `next` / `previous` | Control the user's Spotify playback | Free API (Premium needed) |
| *(Telegram bridge — scripts/telegram_bridge.py, not a tool)* | Chat with Astra from your phone | Free bot token |
| `whatsapp_send` (+ whatsapp_bridge.py webhook) | Send/receive WhatsApp on a business number | Free tier (Meta Cloud API) |
| `instagram_publish` / `instagram_comments` / `instagram_reply` | Post & engage on a business/creator account | Free (official Graph API) |
| `ott_where_to_watch` / `ott_trending` | Which OTT streams what, in your region | Free TMDb key |

Adding a new tool = one file in `app/tools/` (~30 lines). The model discovers it automatically from its JSON schema.

---

## 7. Long-term memory — how Astra remembers you

- When you say *"remember: my name is Arjun, I live in Chennai"*, the model calls `memory_save`.
- The fact is stored in SQLite **with an embedding** (`nomic-embed-text`).
- On every future turn, Astra embeds your new message and pulls the 4 most similar memories into its prompt — invisible, automatic.
- Manage everything in the ⚙ Settings → Memory panel (add, search, delete, clear).

---

## 7b. Voice mode — how Astra hears and speaks

Two free, local engines, no API keys:

| Direction | Engine | Model | Notes |
|---|---|---|---|
| You → Astra | **faster-whisper** | `base.en` (145 MB) | Click 🎤, speak, it transcribes and sends. Use a multilingual model for Tamil-English mixing. |
| Astra → you | **piper-tts** | `en_US-lessac-medium` (63 MB) | Neural voice, synthesized on CPU in ~real-time. |

**The fallback chain** (automatic, in `app/voice.py`): piper → edge-tts (free online) → Windows system voices (`pyttsx3`). If one engine is missing, Astra silently uses the next — voice can never crash the agent.

**Settings** (⚙ → Voice):
- *Auto-read answers out loud* — toggle, remembered per browser
- 🔊 Listen button on every assistant message to replay it
- Voice test box to try the engine instantly

**Tuning** (`config.json` → `voice`):
- `stt_model`: `tiny.en` (75 MB, fastest) / `base.en` (default) / `small.en` (500 MB, most accurate). For Indian-accent English, `small` (multilingual) helps.
- `piper_voice`: any name from the piper voices list on Hugging Face — e.g. `en_GB-alan-medium`.
- `tts_engine`: force `piper`, `edge`, or `system` if you have a favourite.

---

## 7c. Document Q&A — your private RAG system

Upload PDFs, Word files and text documents; Astra answers questions from them.
This is the same *retrieval-augmented generation* (RAG) pattern ChatGPT uses for
file uploads — implemented locally with the embedding model you already have,
so it adds **0 GB** of models.

**How a question about your documents is answered:**

1. **Upload** (⚙ → 📚 Knowledge, or the API). Astra extracts the text
   (pypdf for PDFs, python-docx for Word, UTF-8 for text files).
2. **Chunk** — the text is split into overlapping ~800-character passages
   at paragraph boundaries.
3. **Embed** — every passage becomes a vector via `nomic-embed-text` and is
   stored in SQLite.
4. **Every chat turn**, your question is embedded too, and the 4 most similar
   passages (cosine similarity) are injected into Astra's context with their
   document names.
5. The model answers from those passages and tells you which document the
   information came from. For deeper digging it can also call the
   `knowledge_search` tool explicitly.

**Limits & safety:**
- 25 MB per file; up to 600 chunks per document.
- Scanned/image-only PDFs have no text layer → they're rejected with a clear
  message (OCR is a planned upgrade).
- Everything stays on your machine — documents never leave your PC.

**Tuning** (`config.json` → `knowledge`): `chunk_size`, `chunk_overlap`, `top_k`.

---

## 7d. Vision — how Astra sees

Attach an image (🖼 in the chat box) and Astra looks at it with a small local
vision model — no cloud, no API cost.

**The flow:**
1. The image is resized to max 1024 px and stored in `data/uploads/`.
2. A dedicated vision model describes it (what's shown, any visible text).
3. The description is injected into the chat context, so the main model can
   answer questions about the image immediately.
4. For deeper questions, Astra can call the `vision_query` tool to re-examine
   the image ("what does the sign say?", "how many people?", "is the chart
   trending up?").
5. Follow-up turns remember the image automatically (stored in the chat history).

**Model options** (`config.json` → `vision.model`):

| Model | Size | Quality | Notes |
|---|---|---|---|
| `moondream` ✅ default | 1.7 GB | Good captions, fast | Tiny enough for even a Raspberry Pi |
| `minicpm-v` | 5.5 GB | Very good, strong OCR | Great for documents/charts — still fits 20 GB |
| `qwen2.5vl:7b` | 5.6 GB | Best small vision model | Excellent text reading; needs ~6 GB VRAM headroom |

Swap anytime: edit the config, then `ollama pull <model>`.

**Note:** the vision model loads on demand and Ollama swaps it with the chat
model in VRAM automatically — no manual management needed.

---

## 7e. Autonomous task mode — plan → execute → report

This is the "agentic" layer — the closest thing to giving Astra a job instead
of a question. It uses the classic **plan-and-execute** pattern:

1. **Plan** — a dedicated LLM call asks for a JSON list of 3–6 steps. The parser
   is defensive: it extracts the first `[...]` block from the output, and if the
   model produced anything unparseable, it falls back to a sensible default plan
   (research → analyze → report). The task can never die on a bad plan.
2. **Execute** — each step runs the same ReAct tool loop as chat (web search,
   Wikipedia, calculator, code, files…, up to 6 tool iterations per step).
   Step results are saved to the database as they finish.
3. **Report** — a final LLM call synthesizes all step results into a Markdown
   report, which is streamed to the UI **and saved to `data/workspace/reports/`**.

**True background multitasking:** the goal runs as a server-side task. Every
LLM phase acquires the GPU semaphore individually, so your chat messages and
other tasks interleave fairly — you can keep talking while Astra researches.
Progress is broadcast over SSE; if you close the panel and reopen it, the state
is rebuilt from the database.

**Safety rails:**
- Max 8 plan steps, max 6 tool-iterations per step, step results truncated to 1200 chars for the report.
- Stop button cancels the task (gracefully recorded as "cancelled").
- If the server restarts mid-task, the task is marked "failed — interrupted" on boot, never stuck "running".

**Storage cost: 0 GB** — it's pure orchestration on models you already have.

---

## 7f. Multi-user accounts & admin

Astra is now multi-user — the foundation for sharing it with family, friends
and (later) the public.

**How it works:**
- **First run** — Astra asks you to create the admin account. Passwords are
  hashed with PBKDF2-SHA256 (200k rounds, per-user salt); only the digest is
  stored. Session tokens are random 256-bit values; only their SHA-256 is stored.
- **Data isolation** — every chat, message, memory, document, image and task
  carries an `owner` (username). Every query filters by owner, and every route
  verifies ownership (cross-user access returns 404, not 403, so existence of
  data isn't leaked).
- **Old data is preserved** — pre-multi-user databases get `owner` columns
  automatically; the first admin account inherits all existing data.
- **Admin panel** (⚙ Settings → 👑 Admin): live usage stats per user, create/
  delete user accounts, and a GPU concurrency control (1–4 tasks at once) that
  applies without restarting.
- **Per-user workspaces** — each user's files and task reports live under
  `data/workspace/<username>/`, so they can't read each other's files.

**Sharing on your home Wi-Fi:** Astra already listens on `0.0.0.0` (all
interfaces). Give someone your PC's local IP, e.g. `http://192.168.1.5:8000`,
and they log in with the account you created. (Windows Firewall will ask to
allow Python on first run — allow it on *private* networks only.)

**Security notes for when you go public (Phase 7):** add HTTPS (Caddy/reverse
proxy), rate limiting, and put Astra behind your router's firewall rules — the
current auth is solid for a home network, not yet for the open internet.

---

## 7g. Public deployment — safety, limits, backups, hosting

Phase 7 adds the operational layer that makes Astra safe to expose:

**1. Rate limiting** (`app/ratelimit.py`) — an in-memory sliding-window limiter,
keyed per visitor IP (honours `X-Forwarded-For` behind proxies). Config in
`config.json → public`; the admin can change limits live from the UI without
restarting. Login has a separate, stricter per-IP+username limit (brute-force
protection). Exceeding the limit returns 429 with a `Retry-After` header.

**2. Content safety** (`app/safety.py`) — a word-boundary blocklist (severe
profanity, slurs, self-harm/violence instructions) applied to user input on
chat, tasks and memories before it reaches the model. Extendable via
`public.safety.blocklist`. Honest limit: it's a keyword filter, not a semantic
moderator — see the DEPLOYMENT_GUIDE for real-moderation options.

**3. Security headers** — every response gets `X-Content-Type-Options` and a
referrer policy; public mode adds `X-Frame-Options: SAMEORIGIN` (clickjacking)
and `X-Robots-Tag: noindex`.

**4. Backups** (`scripts/backup.py` / `backup.bat`) — a transaction-consistent
snapshot of the database (SQLite backup API, safe while running) plus all user
workspaces, zipped with a timestamp, pruned to the newest 10, restorable with
`--restore`.

**5. Hosting files** (`deploy/`) — Dockerfile + docker-compose (Ollama+GPU
stack), Caddyfile (automatic HTTPS), systemd unit. The full step-by-step paths
(home + Tailscale, home + domain, cloud GPU) are in **DEPLOYMENT_GUIDE.md**,
including the honest cost tables for going public at ₹0 to users.

---

## 7h. The cloud bridge — GPT-4-class quality on demand

`app/provider.py` gained two providers: **CloudProvider** (speaks the OpenAI
chat-completions/embeddings protocol — works with OpenAI, Groq, DeepSeek,
OpenRouter, Gemini-compat, anything) and **HybridProvider**, which dispatches
by model name:

- model == `cloud.chat_model` → cloud API (streaming SSE with tool-call delta
  assembly + usage tracking)
- model == `cloud.vision_model` → cloud vision (image_url content parts)
- embed model == `cloud.embed_model` → cloud embeddings
- everything else → local Ollama (free, private, unchanged)

The router can auto-route hard questions to the cloud (`cloud.auto_use`), and
the UI shows a "GPT-4 class ☁" entry in the model dropdown plus token usage
under each cloud answer. Test the wiring without spending a rupee with the
bundled mock: `python scripts/mock_openai.py` + point `cloud.base_url` at
`http://127.0.0.1:9999/v1`.

The full cost/hardware analysis (API prices, rented 4090s, dual-3090 builds)
lives in **GPT4_UPGRADE_GUIDE.md**.

---

## 8. Step-by-step install (Windows, zero experience needed)

**One-time setup (~20–45 min, mostly downloads):**
1. Copy the `astra-agent` folder anywhere on your PC (e.g. `C:\astra-agent`).
2. Double-click **`setup.bat`**. It will:
   - check Python (with a download link if missing — tick "Add python.exe to PATH"!),
   - `pip install` the Python packages (server, web search, voice engines),
   - install Ollama (`winget`, or the link if that fails),
   - download the models (Llama 8B ≈ 4.9 GB + 3B ≈ 2 GB + embed ≈ 0.3 GB + vision moondream ≈ 1.7 GB),
   - pre-download the voice models (Whisper ≈ 0.15 GB + piper voice ≈ 0.06 GB),
   - print your storage usage vs the 20 GB budget.
3. **Done.** The window tells you everything is ready.

**Every day after:**
1. Double-click **`start.bat`** → browser opens `http://localhost:8000` → chat.

**First prompts to try:**
- 🎤 *Click the mic and say: "What's the weather in Chennai today?"* — watch it transcribe your voice, search the web, and read the answer back to you.
- 🖼 *Attach a photo with the 🖼 button and ask "what's in this image?"* — Astra looks at it and answers.
- *"Search: what's the latest news about AI this week?"* — watch it run `web_search` and cite sources.
- *"Calculate 18% GST on ₹1,530 plus the total."*
- *"Write a Python script that renames all files in a folder with today's date, then run it."*
- *"Remember that my favourite food is dosa."* — then in a new chat: *"what's my favourite food?"*

---

## 9. Performance tuning

| Symptom | Fix |
|---|---|
| Answers slow to start | SOLVED by start.bat: it pre-warms the brain in the background and sets `OLLAMA_KEEP_ALIVE=24h`, so even the first question is fast. If you start Astra manually instead, the first question after idle pays a 10–40s model-load cost. |
| Search feels slow | `start.bat` pre-warms the brain (biggest win). On top of that, web results are cached for 5 min (`integrations.search_cache_seconds`), searches have an 8s timeout so they fail fast instead of hanging, and results are capped at 4 by default. DuckDuckGo itself can still be slow at peak times — retrying once automatically. |
| Want near-instant hard answers | Run `setup_groq.bat` (free key) — the GPT-4-class cloud brain answers in ~1–2 seconds while the local brain stays for private stuff. |
| Simple questions feel slow | Mostly fixed: short questions now route to the **fast 3B brain** (2–4× quicker than the 8B), and both brains are pre-warmed by start.bat. Raise `routing.fast_max_chars` to send even more questions to the fast brain. |
| Brain "thinks" too long before the first word | Astra sends only the tools relevant to the question (`agent.tool_subset: true`): trivial messages get a 4-tool fast lane (~410 tokens, 89% lighter), themed questions get core + their tools, long ones get core — vs ~3,800 tokens before. Answer length is capped per model (`models.*.max_tokens`). |
| Every question feels slow because of memory/document lookups | Solved: trivial messages skip embeddings entirely, and normal questions embed ONCE and share the vector between memory recall and document search (was 2 embeds). The embedder is also pre-warmed by start.bat. |
| Long conversations get slower | Per-model history windows (`models.*.history_messages`): fast brain keeps 8 messages, smart keeps 16 — less prompt re-processing per turn. Context size is also per-model (`num_ctx`: 2048 fast / 4096 smart). |
| STILL slow? Find out why in 20 seconds | **Speed Doctor** (`check_speed.bat`): detects your GPU + VRAM, shows whether Ollama is using the GPU or the CPU, and measures the real tokens/sec of both brains — then prints the verdict and the exact fix. If it says no GPU / CPU: local models are 10–20× slower, use the free cloud brain. |
| Want maximum speed? | **`turbo.bat`** starts Astra in turbo mode: questions up to 400 chars go to the tiny brain and answer length is capped — the fastest local experience. |
| Cloud error: tool_calls arguments must be a string | Groq requires tool-call `arguments` as a JSON **string**. Astra normalizes automatically on cloud sends while local Ollama keeps native objects. |
| Cloud error: tool_calls id missing | Groq requires an `id` on every assistant tool call. Astra preserves stream ids and synthesizes stable ones for replayed history. |
| Cloud error: role:tool tool_call_id missing | Groq requires every tool result to reference the call's id. Astra pairs each tool message with its preceding call id (`GROQ-TOOL-ID-FIX`) — all three rules are enforced by the bundled mock and regression-tested across 5-turn tool-heavy conversations. |
| Cloud error: model does not exist | Groq renames models over time. Astra self-heals at startup (printed as `[cloud autofix]`): lists your key's models, picks the best, updates config.json, turns on the fast lane. |
| Cloud error 429: "Rate limit reached ... tokens per minute" | Groq's free-tier speed limiter — temporary (it even says "try again in Xs"). Astra now auto-retries 3× waiting the exact seconds Groq asks, switches to the model with the biggest token allowance (kimi-k2 > gpt-oss-120b > qwen3-32b) at startup, and sends ~67% smaller requests in cloud mode. If you still see it, you've hit the ~1,000 requests/day free cap — wait for reset, or upgrade to Groq's Dev tier. |
| No GPU (CPU-only) and everything is slow? | That's physics — CPU inference is 10–20× slower. The fix is automatic: **`setup_groq.bat`** turns on the cloud fast lane (`cloud.auto_use_all`), so EVERY question except pure greetings goes to the free GPT-4-class cloud brain → 1–2 second answers. |
| 8GB GPU getting slower over time? | start.bat now checks your VRAM before pre-warming: it only keeps the big brain hot on 12GB+ cards, so an 8GB card never swaps/thrashes. |
| Fast model feels dumb for a query | Raise `fast_max_chars` threshold… or lower it. Edit `config.json` → `routing` |
| Want true parallelism | GPU with 16 GB+ VRAM → set `"concurrency": 2` in `config.json` |
| Long documents truncated | Reduce `history_messages`; Ollama's context window is ~8k tokens for these models |
| GPU maxed by other apps | Close games/Chrome tabs with hardware acceleration while using Astra |

---

## 10. Upgrade paths (when you want more)

**Inside 20 GB, free:**
- Enable the coder model (Section 2).
- Swap `smart` to Gemma 2 9B or DeepSeek-R1-Distill for a different flavor.
- Add more tools (Google Calendar? Spotify? — see Section 6).
- **RAG on your own documents**: point `memory` at your PDFs/notes folder and let Astra answer from them. (The embedding pipeline is already in place.)

**Beyond 20 GB (one-time hardware):**
- **16 GB VRAM GPU** → Phi-4 14B or Llama 3.1 70B Q4 (40 GB disk) → near-frontier local quality.
- Add a second SSD if you want many models resident.

**When you must have GPT-4-class quality:** local hardware can't match trillion-parameter models — that's physics. Astra's honest design keeps ₹0 cost for everything; use free-tier cloud models (Groq/Gemini free) for the rare "impossible" question by adding a second provider — the provider layer in `app/provider.py` is built to be pluggable.

---

## 11. Security & privacy

- **Nothing leaves your machine** except the web requests your searches need (DuckDuckGo, Wikipedia).
- `code_exec` runs in a subprocess with a 30-second timeout — the same exposure as running Python yourself. Don't let strangers chat with Astra.
- File tools are locked to `data/workspace` — path traversal is blocked.
- Astra serves on `localhost` by default. If you bind it to your LAN (already `0.0.0.0`), know that anyone on your network can use your agent.

---

## 12. Troubleshooting

| Problem | Solution |
|---|---|
| "Cannot reach Ollama" in UI | Open the Ollama app (Start menu). On Linux: `ollama serve` |
| "Missing models" in UI | Run `python scripts/setup_models.py` |
| `'ollama' is not recognized` | Ollama not on PATH — reboot after installing, or use the full path |
| Search returns an error | DuckDuckGo rate-limits occasionally; retry in a minute |
| Very slow first answer | Model is loading into VRAM — second answer is fast |
| Port 8000 in use | Edit `"port"` in `config.json` |
| Out of disk | Disable a model in `config.json`, `ollama rm <name>` |

---

## 13. FAQ

**Is this really like ChatGPT?** It's the same *kind* of system (chat + tools + memory + streaming), running on 8B-parameter local models. Everyday tasks: 80–90% as good. Frontier reasoning: not there — no 20 GB local setup can be.

**Why no API costs at all?** The models are open-weight and run on your GPU; search uses DuckDuckGo; Wikipedia is free. Your only cost is the electricity.

**What happens if my internet drops?** Chat, math, code, files and memory still work — only web search pauses.

**Can I run it without a GPU?** Yes, on CPU (16 GB+ RAM) — expect 10–30 second answers instead of 2–5. All instructions are the same.

**Will this fill my 20 GB?** Default install ≈ 8.7 GB. With the coder model ≈ 13.4 GB. Your chats and files add a few MB.

---

*Built with FastAPI · Ollama · SQLite · DuckDuckGo · zero paid APIs. Your agent, your hardware, your data.*
