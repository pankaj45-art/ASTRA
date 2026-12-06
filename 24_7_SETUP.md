# 🕐 ASTRA 24/7 — the one-page card

**Goal:** use Astra on your phone/tablet anytime, with the laptop OFF.
**The trick:** Astra's *thinking* already happens on the free Groq cloud brain.
The laptop only runs the website/accounts — so we move that small part to a
free always-on server. Then the laptop can stay off forever.

---

## THE PLAN (Render free tier — no credit card, browser only, ~20 minutes)

### A. Put your Astra on GitHub (5 min)
1. Open **github.com** → Sign up → then **+ → New repository** → name `astra-agent` → **Create repository**.
2. On the next page click **"uploading an existing file"**.
3. Drag your **astra-agent FOLDER** into the browser — ⚠️ the *extracted folder*, NOT the `astra-agent.zip` file! (If the folder isn't extracted: right-click the zip → "Extract All…" first.)
4. Click **Commit changes**.

### B. Deploy on Render (5 min)
1. Open **render.com** → **Sign up with GitHub**.
2. Click **New +** → **Blueprint** → pick your `astra-agent` repo → **Apply**.
   (The blueprint reads `render.yaml` — it sets everything automatically.)
3. It will ask for the **ASTRA_GROQ_API_KEY** secret → paste your `gsk_...` key.
4. Wait ~5 minutes → you get a permanent URL: `https://astra-agent-xxxx.onrender.com`

### C. Claim it & celebrate (5 min)
1. Open that URL → **Launch Astra** → create your admin account.
2. Try it from your phone.
3. **Turn your laptop OFF** → open the URL again → Astra still answers. 🎉

---

## THE HONEST NOTES

| Question | Answer |
|---|---|
| Does it really work with the laptop off? | ✅ Yes — Astra now lives on Render's server, not your laptop. |
| Is it instant at all hours? | Mostly. Render's **free** service naps after ~15 min with no visitors; the first visitor then waits ~30–60 s while it wakes. After that: fast. |
| Want ZERO naps at ₹0? | **Oracle Cloud Always Free** never sleeps (needs a credit card only for verification, ₹0 charged). The one-command installer `scripts/server_setup.sh` does the whole Oracle setup over SSH. |
| Want instant + no naps, cheaply? | Render's $7/month plan never sleeps. |
| Do my chats survive? | Yes — they live on the server now. (Copy your laptop's `data/` folder over if you want your old history.) |
| What stops working? | Local-only extras: voice mode, local models, vision (the server has no GPU). Chat, search, tools, tasks and accounts all work. |

---

## OTHER WAYS (ranked by "no card + no terminal" friendliness)

### 🥇 Hugging Face Spaces — the BEST free option (Gradio SDK, not Docker)
No credit card · generous free CPU (2 vCPU, 16 GB RAM) · naps only after **48h**
idle (vs Render's 15 min). NOTE: Docker Spaces now require a paid plan, so use
the FREE **Gradio** SDK — the bundled `app.py` wraps Astra's FastAPI server:
1. **huggingface.co** → sign up (free, no card) → **New Space**.
2. Choose the **Gradio** SDK (NOT Docker) · name it `astra-agent` ·
   hardware: **CPU basic (free)** → **Create Space**.
3. Click the **Files** tab → **Add file → Upload files** → drag in EVERYTHING
   from your extracted astra-agent folder (app/, scripts/, deploy/, app.py,
   README.md, config.json — all of it) → **Commit**.
4. **Settings → Variables and secrets** → add secret `ASTRA_GROQ_API_KEY`
   = your `gsk_...` key → the Space rebuilds automatically.
5. Open `https://YOURUSERNAME-astra-agent.hf.space` → the Astra website loads
   → **Launch Astra** → create the admin account first → laptop OFF →
   Astra answers from the phone. 🎉
*Caveat: after 48h idle, the first visitor waits ~30–90s for the cold start.
The /status page shows a small card; the website and /app are Astra itself.*

### 🥈 Koyeb — one free web service, usually no card
1. **koyeb.com** → sign up (some regions may ask for card verification).
2. Deploy from your GitHub repo (or container image) with the Dockerfile path
   `deploy/Dockerfile.cloud`, env `ASTRA_GROQ_API_KEY` set.
3. Free instance: 512 MB RAM / 0.1 vCPU — plenty for Astra's cloud-brain mode.
*Caveat: reports vary on whether the free service sleeps; test it after setup.*

### 🥉 A tiny paid VPS — ~₹150–400/month, ZERO quirks
Hostinger/OVH/Contabo's smallest VPS: always-on, never sleeps, no cold starts.
Then it's just: upload the folder → `sudo bash scripts/server_setup.sh` → done.
(All the one-command setup for this is already in your zip.)

### 🏠 A tiny always-on device at home — one-time ~₹2–5k, ₹0/month
A Raspberry Pi (or old Android phone running Termux) runs Astra at home 24/7;
your laptop stays off forever. The cloudflared tunnel (`share.py`) gives it a
public URL. Hardware route: more setup, but zero monthly cost and zero napping.

---

## IF THE BUILD FAILS AGAIN
The #1 cause last time: GitHub had the **zip instead of the folder**, or old files
without `deploy/`. Fix: delete the repo → make a new one → upload the extracted
folder from the **newest zip** → re-apply the Blueprint. (Every file the server
needs is inside this zip: Dockerfile.cloud, render.yaml, config.cloud.json.)

## WHAT YOU'LL HAVE AT THE END
Astra running 24/7 on a free server · permanent URL · works on any phone/tablet ·
laptop off, forgotten. Your private GPT-4-class agent, always reachable.
