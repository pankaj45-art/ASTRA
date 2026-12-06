# 🌍 Astra Agent — Deployment Guide (Phase 7)

*From a home PC to a service the public can use — every step, with honest trade-offs.*

---

## 0. Is Astra ready for the public? An honest checklist

| Requirement | Status in Astra v7 |
|---|---|
| User accounts & login | ✅ Multi-user with hashed passwords & tokens |
| Data isolation | ✅ Per-user chats, memories, documents, tasks |
| Anti-abuse (rate limiting) | ✅ Per-visitor sliding window + login brute-force lockout |
| Content safety | ✅ Basic keyword filter (extendable) — see §6 for honest limits |
| Security headers | ✅ nosniff, referrer policy, frame protection in public mode |
| Backups | ✅ One-command snapshot & restore (`scripts/backup.py`) |
| HTTPS | ✅ Ready via Caddy (`deploy/Caddyfile`) |
| Container hosting | ✅ `deploy/Dockerfile` + `docker-compose.yml` |
| Monitoring | ✅ `/api/health` endpoint + admin usage stats |

**What it does NOT have yet (know this before you launch):** a semantic moderation model, email verification, per-user storage quotas, load balancing across multiple GPUs. Fine for a small public beta; not for a million users.

---

## 1. Choose your path

### Path A — Friends & family over the internet (₹0/month) ⭐ recommended first
Use **Tailscale** (free mesh VPN) so only invited people can reach your PC.
1. Install Tailscale on your PC and on their phones.
2. Give them your Tailscale IP — e.g. `https://astra.tailnet-name.ts.net:8000` — or set up Tailscale Serve for HTTPS.
3. Create their accounts in ⚙ Settings → 👑 Admin.
No ports open to the internet, no domain needed, no attack surface.

### Path B — Public over your home internet (₹0/month + domain ~₹800/year)
1. Buy a domain (e.g. `astra.example.com`) and point an A record at your home IP.
2. Port-forward 443 (and 80) in your router to your PC.
3. Install **Caddy** (automatic HTTPS): `caddy run --config deploy/Caddyfile`.
4. Turn on **Public mode** in ⚙ Admin, set a sane rate limit (e.g. 60/min).
*Watch out:* home ISPs often block ports / use CGNAT; your upload bandwidth and electricity are the ceiling.

### Path C — Cloud GPU server (₹0 API cost becomes small hosting cost)
Rent a GPU VPS, deploy with the included Docker stack:

| Provider | GPU | Approx. cost | Notes |
|---|---|---|---|
| RunPod | RTX 4090 / 3090 | ~₹29–65/hour | Pay-per-use, best for testing |
| Vast.ai | 3090/4090 | ~₹13–35/hour | Cheapest on-demand GPUs |
| Hetzner + local GPU | — | — | Own hardware in a datacenter |
| Hugging Face Spaces | CPU only | Free | ❌ too slow for 8B models |

*A public 8B-model service realistically costs ₹15k–50k/month of GPU time at ₹0 to users — that's the business question you must answer before launch (ads? limits? donations?).*

**Deploy on the cloud GPU box:**
```bash
git clone <your-copy-of-astra-agent> && cd astra-agent
docker compose up -d                      # ollama + astra
docker compose exec ollama ollama pull llama3.1:8b-instruct-q4_K_M
docker compose exec ollama ollama pull llama3.2:3b-instruct-q4_K_M
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull moondream
# point your domain at the server, add Caddy:
caddy run --config deploy/Caddyfile
```
For a bare-metal Linux box instead of Docker: `cp deploy/astra.service /etc/systemd/system/ && systemctl enable --now astra` (after `pip install -r requirements.txt` + Ollama install).

### Path D — 24/7 with the laptop OFF: a tiny always-on server (₹0–500/month) ⭐ the "anytime" path

**The key insight:** if your Astra runs in cloud-brain mode (all questions go to
Groq — the standard setup on a laptop without a GPU), then your laptop only
serves the website, accounts and chat — the *thinking* happens on Groq's free
servers. So any small always-on computer can replace the laptop entirely:

| Option | Cost | What you get |
|---|---|---|
| **Oracle Cloud Always-Free** (2× 1GB ARM VM) | **₹0/month, forever** | Small server that never sleeps — perfect for Astra in cloud-brain mode |
| Cheap VPS (Hostinger / Vultr / Hetzner CX22) | ~₹300–500/month | 1–2 GB RAM is plenty (no GPU needed!) |
| DigitalOcean / AWS Lightsail | ~₹500/month | Easiest consoles for beginners |

**Deploy in ~10 minutes (no GPU needed) — one command does the setup:**
1. Create the VM (Ubuntu 22.04/24.04). On Oracle: choose the **Always Free** shape.
2. From your laptop, upload the astra-agent folder to the server:
   ```
   scp -r astra-agent ubuntu@YOUR-SERVER-IP:/home/ubuntu/
   ```
   (Windows 10/11 has scp built in — run it in cmd from the folder that
   CONTAINS your astra-agent folder.)
3. SSH in: `ssh ubuntu@YOUR-SERVER-IP`, then:
   ```
   sudo bash /home/ubuntu/astra-agent/scripts/server_setup.sh
   ```
   The script installs Python, moves Astra to /opt/astra-agent, creates a
   venv, switches config to cloud-brain server mode, asks for your Groq key,
   and installs the auto-restart service. It ends with:
   ```
   DONE. Astra is running on port 8000.
   ```
4. Open port 8000 in the cloud provider's firewall (and `sudo ufw allow 8000`
   on the server). For a friendly https URL instead of the raw IP, run
   `share.py` on the server once (or use Tailscale Funnel — see §2).
5. FIRST STEP: open `http://YOUR-SERVER-IP:8000` and create the admin
   account before anyone else does.

**Now turn your laptop OFF whenever you like** — Astra lives on the server and
answers 24/7. The free Groq tier limits (~1,000 questions/day) still apply.

### Path E — 100% browser-only, no card, no terminal (Render.com free tier) ⭐ easiest of all

If Oracle's signup feels heavy, use **Render's free tier + GitHub** — you can do
everything in the browser (drag & drop, no SSH, no credit card):

1. **github.com** → sign up (free, no card) → **New repository** → name it
   `astra-agent` → click **"uploading an existing file"** → drag your whole
   `astra-agent` FOLDER into the page → **Commit changes**.
2. **render.com** → sign up with GitHub → **New +** → **Web Service** →
   connect the repo → set:
   - Runtime: **Docker**
   - **Dockerfile Path:** `deploy/Dockerfile.cloud`
   - Add environment variable: `ASTRA_GROQ_API_KEY` = your `gsk_...` key
   - Plan: **Free** → **Create Web Service**
3. Wait ~5 minutes → Render gives you a permanent HTTPS URL:
   `https://astra-agent-xxxx.onrender.com` — no Error 1033, works from anywhere.
4. Open it and create the admin account FIRST, then turn your laptop OFF. ✅

**Honest notes about Render free:**
- The service **sleeps after ~15 minutes with no visitors**; the first request
  afterwards takes ~30–60 seconds to wake it (fine for friends; for instant
  24/7 use the ~$7/month plan, which never sleeps).
- The disk is ephemeral: chats survive sleeps but reset on re-deploy
  (push updates carefully; download `data/` if you need the history).

**Hugging Face Spaces** is another free no-card option (New Space → Docker →
upload the files → Secret `ASTRA_GROQ_API_KEY`); its free tier also
hibernates when idle.

**Honest trade-offs:**
- Your chats now live on the rented server (set a strong admin password, and
  see the hardening checklist in §3).
- Local-only features (local models, voice transcription, vision) are disabled
  in cloud-brain mode — you keep chat, search, tools, tasks and accounts.
- To bring your existing chat history, copy the `data/` folder from your
  laptop to the server before first start.

---

## 2. Turn on Public mode

In the UI: ⚙ Settings → 👑 Admin (admin only), or edit `config.json`:

```json
"public": {
  "enabled": true,
  "rate_limit": { "enabled": true, "requests": 60, "window_seconds": 60 },
  "login_limit": { "requests": 5, "window_seconds": 60 },
  "safety": { "enabled": true, "blocklist": [] }
}
```

What changes in public mode:
- **X-Frame-Options: SAMEORIGIN** (stops clickjacking) and **X-Robots-Tag: noindex** (stays out of search engines).
- You should also set the rate limit to ~30–60/min per visitor — an 8B model on one GPU can only serve so many tokens, and the queue protects you, but rate limiting protects the queue.

---

## 3. Hardening checklist (do ALL of these before opening the firewall)

1. ✅ **Public mode on** with a strict rate limit.
2. ✅ **Admin password** is long and unique (never the default).
3. ✅ **HTTPS only** — Caddy gives you this automatically.
4. ✅ **Firewall**: allow only 80/443 (and 11434 *never* — Ollama must not be public; it has no auth!).
5. ✅ **Backups**: schedule `python scripts/backup.py` daily (Windows Task Scheduler / cron) and copy `backups/` off-machine.
6. ✅ **Updates**: `pip install -U -r requirements.txt` and `ollama pull` monthly.
7. ✅ **Logs**: keep the console output (or `journalctl -u astra`) — you'll need it to investigate abuse.
8. ✅ **Terms of service**: tell users what you store (their chats), that an AI may be wrong, and your content policy. A legal note is your responsibility, not this guide's.

---

## 4. Backups & disaster recovery

```bash
python scripts/backup.py                 # → backups/astra-backup-20260820-140000.zip
python scripts/backup.py --list          # see what's saved
python scripts/backup.py --restore backups/astra-backup-XXXX.zip
```

The backup contains a transaction-consistent snapshot of `astra.db` (safe even while the server runs), all user workspaces/reports, and uploaded images. It keeps the newest 10 and prunes the rest.

**Schedule it:**
- Windows: Task Scheduler → daily → `python scripts\backup.py` in the astra-agent folder (or just `backup.bat`).
- Linux: `crontab -e` → `0 3 * * * cd /opt/astra-agent && python3 scripts/backup.py`

---

## 5. Monitoring & operations

- **Is it alive?** `curl https://your-domain/api/health` → shows Ollama status and any missing models. Wire this into any uptime monitor (UptimeRobot free tier works).
- **Who's using it?** ⚙ Admin shows per-user chats/messages/tasks/documents in real time.
- **Is the GPU melting?** On the server: `nvidia-smi` (GPU % and memory), and Ollama's own logs.
- **Load control**: the ⚙ Admin concurrency control (1–4) throttles how many GPU tasks run at once — lower it if users report slowness.
- **Escalating**: when one GPU isn't enough, run a second Astra instance behind a load balancer pointing at a second Ollama server (`OLLAMA_URL` env var). Sessions are stored per-instance, so run them with sticky sessions.

---

## 6. Moderation — the honest section

Astra's built-in filter is a **keyword blocklist** (severe profanity, slurs, self-harm/violence instructions), checked on user input before it reaches the model. You can extend it:

```json
"safety": { "enabled": true, "blocklist": ["extra term", "another one"] }
```

**What it does NOT catch:** sarcasm, veiled insults, disguised text (l33tspeak), harmful medical advice phrased politely, or bad *output* from the model itself. The model's own system prompt strongly biases it toward helpful, honest, safe answers — but a 7B model is not a safety system.

**Before a serious public launch, add one of these:**
- A free-tier moderation API call per message (content-safety APIs have free tiers, e.g. Google's safety settings in Gemini free tier), or
- A second local "classifier" pass with a small model fine-tuned on toxicity.

That's the one place where spending a little (or integrating a free tier) is genuinely worth it.

---

## 7. Scaling notes (what happens when people actually come)

| Symptom | Fix |
|---|---|
| Queue grows long | Lower rate limit, raise concurrency, add a second GPU |
| Chat latency spikes | Check VRAM: two 8B models fighting = thrash; disable the 3B or keep-alive tuning |
| Disk filling | `data/` grows with chats/uploads — move it to a big SSD, prune TTS cache |
| Users demand GPT-4 quality | Honest answer: 70B model (needs 40GB VRAM → cloud 48GB GPUs ~₹70–120/hr) |
| International users | Whisper `small` (multilingual) + system prompt already answers in the user's language |

---

## 8. Cost reality table (public launch at ₹0 to users)

| Setup | Monthly cost | Capacity |
|---|---|---|
| Home PC + Tailscale | ₹0 | 5–30 friends |
| Home PC + domain + Caddy | ~₹70 (domain) | 20–100 users, best-effort |
| Cloud 4090 (RunPod) always-on | ~₹25k–45k | 200–1000 concurrent-ish, queued |
| 2× cloud 48GB GPUs (70B model) | ~₹60k–90k | "ChatGPT-like" quality, real scale |

*The business model question (ads, freemium, community donations) is yours to answer — the engineering is now in place either way.*

---

*Phase 7 complete — Astra is deployable end-to-end: code, safety, ops and docs. 🎉*
