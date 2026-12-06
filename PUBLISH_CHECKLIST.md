# Publish Checklist — Astra Agent

Everything you need before (and after) you publish Astra publicly.

## ✅ Done in v3.5.0
- [x] **Public showcase page** — `/tools` lists every capability, no login needed
- [x] **License** — MIT (`LICENSE`)
- [x] **Friendly 404 page** — no more ugly errors for visitors
- [x] **Social sharing tags** — Open Graph + Twitter cards on the landing page
- [x] **Working suggestion chips** — new chats show clickable example prompts
- [x] **Version badge** — live version shown in the sidebar footer
- [x] **Landing page** — techy dark theme, live tool count, live version badge
- [x] **README + CHANGELOG + ROADMAP** — full docs in the repo

## ☁️ Hosting (pick one)
- **Hugging Face Space (free)** — `app.py` + `README.md` (sdk: gradio). Upload,
  set the `ASTRA_GROQ_API_KEY` secret, done. This is the fastest way to go
  public today.
- **Render free tier** — `render.yaml` included.
- **Any VPS** — `deploy/` has Dockerfile, systemd unit, Caddy HTTPS config,
  and the full 24/7 guide is in `24_7_SETUP.md`.

## 📣 Announcement kit
1. **One-line pitch**: "Astra — a private AI agent with 57+ tools: live
   search, places near you, expenses, reminders, EMIs, festivals, voice and
   vision. Free, no API keys."
2. **Screenshots**: landing page, chat, `/tools` page, a good answer with
   citations.
3. **Demo questions** (all work instantly):
   - `when is diwali`
   - `suggest shops to buy recycled notebooks near velacheary`
   - `what is the EMI for a 5 lakh loan at 8.5% for 3 years`
   - `remember that my name is Pankaj` → then `hello`
   - `good morning` (daily briefing)

## 🛡 Legal & safety (before a big public launch)
- [ ] Privacy policy page (data stays local; only searches you ask for hit
      the internet; cloud brain optional)
- [ ] Terms of use (as-is software, no warranty — MIT covers this)
- [ ] Keep the content-safety filter on (it is, by default)
- [ ] Rate limiting is on by default — keep it that way on public hosts

## 🚀 After launch
- Watch the logs for errors users hit, and keep bumping the version
- Add features from `ROADMAP.md` — every release makes the pitch stronger
