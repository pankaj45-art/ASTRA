# 🌍 Astra Agent — Website & 24/7 Access Guide

*Astra now ships with a public website built in. This guide covers what the
site is, how to customise it, and — the key part — how to keep Astra reachable
"whenever", so people can visit any time.*

---

## 1. The website (built in, zero extra setup)

Astra's server now serves two pages:

| Address | What it is |
|---|---|
| `/` | **The public website** — marketing homepage: what Astra does, features, integrations, privacy, FAQ, and a big "Launch Astra" button |
| `/app` | **The chat application** — login → chat (the interface you know) |

Anyone who can reach your Astra server sees the website first — it IS the
front door of the product. No extra hosting needed for the site itself; it
runs from the same server as the AI.

**Customise it:** edit `app/ui/landing.html` (plain HTML + CSS, fully
self-contained — no build step). Change the name, tagline, colours, or the
demo conversation in minutes.

---

## 2. Share instantly — a free public URL in one click ⭐ NEW

Astra ships with a built-in **Share** button:

1. Keep the Astra black window open (`start.bat`).
2. Double-click **`share.bat`**.
3. After ~5 seconds it prints a public URL like:
   ```
   https://astra-xxxx.trycloudflare.com
   ```
4. Send that URL to ANYONE — it works on phones, tablets and computers
   anywhere in the world. Astra's website greets them; `/app` is the chat.

**How it works:** Cloudflare's free Quick Tunnel (`cloudflared`) — no account,
no credit card, no router changes, works behind any internet connection.
share.bat downloads the tunnel tool automatically the first time.

**The rules of the URL:**
- Works while BOTH windows stay open (Astra + share) and the PC is on.
- The URL is new every time you run share.bat (fine for casual sharing).
- First visitor must NOT be before you: open the URL yourself and create the
  admin account first, otherwise a stranger could claim admin!

**Want a PERMANENT URL (same address every day)?** Two options:
- **Tailscale Funnel** (free): install Tailscale, run
  `tailscale funnel 8000` → a stable `https://your-pc.ts.net` URL.
- **Your own domain**: buy one (~₹800/year), point it at Cloudflare, create a
  free named tunnel: `cloudflared tunnel create astra` +
  `cloudflared tunnel route dns astra astra.yourdomain.com`. Then the URL is
  truly yours forever.

## 2b. Astra as a phone APP (PWA)

Astra is now an installable app on any phone:
1. Open Astra's URL in Chrome/Safari on the phone.
2. Chrome menu (⋮) → **"Add to Home Screen"** / Safari → Share → **"Add to Home Screen"**.
3. Astra appears with its own icon, opens full-screen — just like an app.

(Technically a PWA: manifest + service worker + icons ship with Astra.)

## 3. The honest reality of "access whenever"

The website and the AI run from **your computer**. "Whenever" therefore
means: *your computer must be on, and reachable.* Three ways to do that:

### Option A — Home PC, always on, private sharing (₹0/month) ⭐ easiest
1. Keep the PC on (disable sleep: Settings → Power → "Never").
2. Make Astra start automatically:
   - Windows: Task Scheduler → Create Task → At logon → run `start.bat`.
   - Linux: use the provided systemd unit (`deploy/astra.service`).
3. Share via **Tailscale** (free): friends install Tailscale and open
   `https://your-machine-name:8000` from anywhere — no open ports, no domain.
   *(Best for the "closed beta" stage — see PUBLIC_READINESS.md.)*

### Option B — Home PC + your own domain (≈₹70/month for the domain)
True public URL anyone can type:
1. Buy a domain (~₹800/year) and point its A record at your home IP.
2. In your router: port-forward 443 → your PC.
3. Install **Caddy** and run `caddy run --config deploy/Caddyfile` —
   automatic HTTPS, renewing certificates, 32 MB upload allowance.
4. Your website is then live at `https://yourdomain.com` with `/app` for chat.
*Watch-outs:* some Indian ISPs block ports or use CGNAT (call and ask for a
static/public IP — most provide one on request). Your upload bandwidth sets
the ceiling for users.

### Option C — Cloud GPU server (always on, scales, costs)
For real public usage, host Astra where the internet never sleeps:
1. Rent a GPU box (RunPod 4090 from ~$0.34/hr; or a VPS for small betas).
2. `git clone` your astra-agent folder, `docker compose up -d` (both files
   are already in `deploy/`), pull the models, run Caddy.
3. Full steps + cost table: **DEPLOYMENT_GUIDE.md** §1–§8.

---

## 4. The 24/7 checklist (do all of these)

1. ✅ PC power plan: never sleep, never hibernate (on power AND battery).
2. ✅ Auto-start Astra at boot (Task Scheduler / systemd).
3. ✅ Auto-restart on crash: the systemd unit has `Restart=always`; on Windows
   add the same via Task Scheduler "Restart on failure".
4. ✅ Windows Firewall: allow Python on **Private** networks only (it prompts
   the first time — say yes on private).
5. ✅ Port 11434 (Ollama) must NEVER be open to the internet — it has no auth.
   Only 443/80 for Astra.
6. ✅ Daily backups: schedule `scripts/backup.py` (Windows Task Scheduler /
   cron) and copy `backups/` somewhere off-machine.
7. ✅ Uptime monitoring: point UptimeRobot (free tier) at `https://yourdomain/api/health`.
8. ✅ Monthly housekeeping: `pip install -U -r requirements.txt`, `ollama pull`
   the models, check disk space.

---

## 5. What visitors experience

1. They open your address → see the **website** (features, FAQ, launch button).
2. Click **Launch Astra** → `/app` → the login screen.
3. First-time setup: if no admin exists yet, the FIRST person to open /app
   creates the admin account — so claim your account before sharing the link!
4. You create accounts for others in ⚙ Settings → 👑 Admin.

---

## 6. Ready-for-public checklist

The website is the front door; the go/no-go for strangers remains the
**PUBLIC_READINESS.md** three items: compute capacity, output moderation,
and DPDP legal docs. Ship the website to friends today (Option A) and climb
the ladder as usage grows.
