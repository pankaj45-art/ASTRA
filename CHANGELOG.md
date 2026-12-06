# Astra Agent — Changelog

## v5.23.1 — The color fix: no more black-and-white videos (Sep 2026) 🎨

Root-caused the "black and white, poor quality" report — THREE stacked
bugs, all fixed and regression-locked:

- 🔦 **Vignette bug** — the concentric-ellipse vignette overdrew itself:
  the largest ellipse covered the WHOLE canvas with black, crushing
  every white to gray and desaturating all colors. Rebuilt as a proper
  radial alpha mask: center untouched, edges darken smoothly
- 🎨 **First-frame palette bug** — Pillow builds the GIF's global
  palette from the FIRST frame only; the dark title card was poisoning
  every frame's colors. The title card is now a movie-poster mosaic of
  ALL scenes (blurred, with pure black/white strips drawn after the
  blur) so the palette covers the whole video; the vector title card
  adds hero/villain minis + black strips for the same reason
- 🔤 **Invisible-text bug** — bare ImageFont.load_default() renders
  NOTHING in Pillow 12, so on machines without DejaVu (like the Space)
  every caption, bubble and title silently vanished. Fonts now fall
  back to load_default(size), which always draws
- ☀️ **Auto-exposure** — dark AI frames are lifted up to 2x so night
  scenes stay readable; color-pop saturation boost kept
- Tested live with real AI frames: vivid chroma (0.27-0.32), readable
  captions, dialogue bubbles visible, all frame counts intact

## v5.23.0 — AI-CINEMATIC MODE: real movie-frame visuals (Sep 2026) 🎥

The "lame" vector characters are now only the offline fallback. The
DEFAULT renderer is a real cinematic animatic:

- 🎥 **Real AI art per scene** — every scene is a genuine AI-generated
  cinematic frame (film-still prompts: 35mm, dramatic lighting, depth
  of field), so the video looks like a real movie storyboard, not
  stick figures
- 🎞️ **Camera work** — Ken Burns push-ins (slow zoom + pan alternating
  per scene), crossfade transitions between scenes, cinema letterbox
  bars with the caption inside, film vignette
- 🎨 Styles map to the art: cinematic film stills / comic-book ink &
  halftone / neon-noir glowing scenes
- 💬 Dialogue bubbles drawn over the frames; 🎵 adaptive soundtrack;
  🎙️ optional narration; 📄 storyboard PDF — all kept
- 🎬 Animated title card (blurred first frame, rising title) and THE
  END card (blurred last frame, sparkles)
- 🛡️ Graceful: if the free image service is unreachable, the vector
  animation engine takes over automatically (labelled in the reply)
- 🎨 Caption/bar colors reserved as pure black/white so GIF palette
  quantization can never eat the text

## v5.22.1 — Export fairness (Sep 2026) ⚖️

- Data export now processes workspace files smallest-first, so large
  generated videos can never starve small documents out of the export
  budget; over-budget binaries are still listed as metadata-only
  entries instead of vanishing

## v5.22.0 — The animation studio upgrade (Sep 2026) 🎨🎬

"Looks lame" — fixed. The video renderer was rebuilt into a real
animation studio:

- 🖼️ **2× supersampled rendering** — every frame is drawn at 1280×720
  and downscaled with LANCZOS → smooth, crisp, professional edges
- 🎨 **Three art styles** — cinematic (soft light), comic (thick ink
  outlines, halftone sky, POW/ZAP bursts, speed lines) and neon (night
  city, glowing characters and bubbles). Say "comic" or "neon" in your
  request, or auto-detected
- 🏃 **Real animation skills** — walk cycles with swinging arms,
  fluttering capes, blinking eyes, bobbing bodies, screen shake in
  battle scenes
- ✨ **Great effects** — glows on characters and energy bolts,
  lightning between hero & villain, floating hearts with glow, sparkles,
  confetti, falling leaves, scene transitions (fade / white flash),
  animated title card and THE END card
- 🏙️ **Rich scenes** — city skyline with lit windows, layered park
  hills, flowers, bench, sun & clouds
- 💬 Dialogue bubbles with speaker names, colored borders and tails
- 🎵 **Scene-adaptive soundtrack** — calm scenes play soft, battles
  get driving percussion (verified: battle track measures ~65% louder),
  plus optional voice narration
- 📐 Frame-timing integrity — the title card animates so no frames are
  dropped from the GIF

## v5.21.0 — The video director: real plots, dialogue & sound (Sep 2026) 🎬🎵

"Design a 60-second hero vs villain animation" now delivers the story
you asked for — not a generic placeholder:

- 🦸 **Hero vs Villain template** — five real scenes: city in danger →
  hero arrives → first clash → final showdown → victory, with a
  cape-wearing hero and villain drawn frame by frame, plus a lightning
  flash in the battle scene
- 💬 **Dialogue bubbles** — every template now has real conversation
  drawn into the frames with speaker names and bubble tails:
  ("This city belongs to me!" / "You dare challenge me?" / "For
  everyone I love…"), and the love story got its full conversation too
- 🎵 **Soundtrack** — a procedural music track (soft chords, plucked
  melody, gentle percussion) is generated as a WAV for every video;
  animated GIFs can't carry sound, so the track ships alongside
- 🎙️ **Voice narration** — the dialogue is narrated with the Indian
  English voice (edge-tts) into an MP3 whenever the voice service is
  reachable; skipped gracefully when offline
- 📄 Storyboard PDF now includes the dialogue lines and titles
- 🧹 Generic requests get captions cleaned of "60-second video of…"
  phrasing, so even generic stories read naturally

## v5.20.1 — Video clarity + real-mode proof (Sep 2026) ✨

- 🎨 **Sharper animation** — characters get dark outlines (crisp against
  the scenery), a taller caption bar with an accent border and larger
  bold text, bigger scene captions
- ✅ **Real-mode proof** — a new test forces the REAL (non-demo) agent
  path with a stub renderer and confirms the VIDEO GUARANTEE pre-fires
  design_video with the right duration & scenario even when the model
  brain has never heard of the tool (the exact Space scenario) — 8/8

## v5.20.0 — Astra makes REAL animated videos (Sep 2026) 🎬

"Design me a 1min animated video of a boy meeting a girl in the park…"
used to end in text descriptions, a wrong diagram tool, and a
storyboard link that didn't exist. Now Astra truly animates:

- 🎬 **design_video** — a real animation renderer in pure PIL: plans
  the scenes, draws every frame (moving characters, scenery, captions,
  scene transitions, progress dots) and produces a real ANIMATED VIDEO
  file. Built-in love-story template (park meeting → talking → walking
  → floating hearts → the proposal with a sparkling ring) and a generic
  template for any other story. 5-60 seconds, configurable size
- ▶️ The video PLAYS right in the chat (GIF served with the correct
  content type — image endpoint fixed), plus a downloadable video file
- 📄 **Storyboard PDF** generated with every video: scenes, timings and
  production notes — a REAL file with a REAL link
- 🎯 **VIDEO GUARANTEE** — video/animation/cartoon requests pre-fire
  design_video (duration parsed: "1min" → 60s), and the diagram/logo
  tools are removed from that turn so the model can't misroute
- 🩹 **Marker sanity** — the model sometimes INVENTED file names
  ("Storyboard_Boy_Girl_Park.pdf" → "not found"). Any [file:X] marker
  that doesn't match a really-created file is now shown as plain text,
  so dead links are impossible
- 🎭 Demo trigger: the preview renders a shorter clip (20s cap) so it
  stays snappy

## v5.19.1 — "Show me how X looks" now shows the picture (Sep 2026) 🖼️

The photo guarantee missed natural phrasings like "show me HOW the
phoenix mall looks" — Astra fell back to web search and returned text
links instead of a picture. Fixed:

- 🗣️ **Wider photo detection** — "show me how X looks", "show me what X
  looks like", "i want to see X", "let me see X", "show me the X" now
  all trigger place_photo (with a deny-list so "show me the code /
  chart / files / report" never misfires)
- 📍 **Location-aware queries** — "…that is located in Velachery" is
  appended to the image search, so the real Phoenix Marketcity picture
  is found instead of some other "Phoenix Mall" in the world
- 🎭 Matching demo triggers, so the preview answers these phrases too

## v5.19.0 — Worldwide places: any location, any distance, any photo (Sep 2026) 🌍

Two big guarantees added:

- 📷 **place_photo — a REAL picture of any place on Earth.** Three-layer
  pipeline: Wikipedia's curated photo (cities, landmarks, monuments,
  countries) → Wikimedia Commons image search → AI-generated picture as
  the last resort. "photo of the taj mahal", "show me the eiffel
  tower", "what does mount fuji look like" now ALWAYS produce a real
  image in chat, with a one-line description
- 🎯 **PLACE-PHOTO GUARANTEE** — photo requests pre-fire place_photo
  before the model answers (generation requests like "generate an
  image of a cat" still go to the art tools)
- 📍 **WHERE-IS GUARANTEE** — "where is X" / "where's X" pre-fires
  geocode, so a real location (coordinates + address) is guaranteed for
  any place in the world; nearby-search questions ("where is the
  nearest ATM") are left to places_near
- 🗺️ **Worldwide distance patterns widened** — "how far is it from X to
  Y", "how many km is X from Y", "how far apart are X and Y", "how
  long does it take to drive from X to Y" — all pre-fire travel_route
  (OSRM road distance, haversine fallback, city disambiguation) for
  any two places on Earth
- 🧠 **PLACE RULES** in the system prompt: always echo image links and
  file markers verbatim
- 🏷️ New keywords + demo triggers (photo of / picture of / show me a
  photo / what does X look like / where's / how far apart / how many
  km…) and a routing conflict fixed ("what does" now keeps both the
  dictionary and the photo tool)

## v5.18.6 — Distance questions always get real answers (Sep 2026) 🗺️

"At how much distance is phoenix mall located from perungudi" used to
fail — the model mashed both places into one geocode query, it returned
nothing, and the quiet brain echoed the error. Now fixed end-to-end:

- 🎯 **ROUTE GUARANTEE** — distance questions ("how much distance is X
  from Y", "how far is…", "distance between X and Y", "distance from X
  to Y", "X to Y distance") are parsed deterministically and
  travel_route fires BEFORE the model answers — a real distance reply
  is guaranteed even if the brain goes quiet or picks the wrong tool
- 🧭 **Robust geocoding** — compound queries like "Phoenix Mall,
  Perungudi, Chennai" are split into candidates and retried part by
  part (longest first), each part disambiguated with the user's city —
  verified live: Phoenix Mall resolves correctly and the route reads
  "4.3 km, about 7m" to Perungudi
- 📏 **Straight-line fallback** — if the OSRM road-router is busy,
  Astra still answers with the great-circle distance and says so,
  instead of an error
- 🏷️ New keywords (how much distance / distance between / distance
  from / distance is / located from / km from…) + a demo trigger so
  the preview answers distance questions too

## v5.18.5 — Final static-scan fixes (Sep 2026) 🔬

Sixth audit round — a full undefined-name scan of every module:

- 🎤 **voice.py crash fixed** — transcribe_cloud (the mic-to-text path
  on the Space) used `os.environ` without importing `os` → every cloud
  transcription would have raised NameError. Now fixed and verified
- 🧭 **8 keyword-routing conflicts resolved** — eight keywords were
  listed twice with DIFFERENT tool lists, and Python silently kept only
  the last ("write a script" forgot the code tools, "biryani" forgot
  nearby restaurants, "screenshot" forgot vision, "transcript" forgot
  YouTube…). Every duplicate now carries its merged, complete tool
  list — plus a runtime merge safety-net for future versions
- ✅ Also verified this round: the HF Space entry point app.py is
  correct (Gradio SDK wrapper, PORT handling, cloud self-heal), README
  frontmatter intact, and every remaining scan warning is cosmetic
  (unused locals / repeated assignments only)

## v5.18.4 — Final polish round (Sep 2026) 💎

Fifth audit round — untested corners verified and real fixes:

- ⏱️ **Fast-goal stream hang fixed** — a quick autonomous task could
  finish BEFORE the browser subscribed to its event stream, so the
  terminal event was broadcast to nobody and the task panel spun on
  heartbeats forever. Subscribing to an already-finished goal now
  replays its final event (report/error/cancelled) from the stored
  state and closes immediately
- 📊 **data_chart auto-column** — when the model picks a text column
  (it usually picks the first one!), the tool now finds the first
  NUMERIC column and charts that instead of failing. "chart my sales
  data" finally produces a real chart even when column selection is
  sloppy
- 🎯 **Demo routing for data charts** — "chart my sales/expenses
  data…" now fires data_chart in the preview instead of falling into
  the image-description tool
- ✅ Verified live this round: the autonomous goal pipeline
  (plan → tools → report → done), concurrency (two messages at once →
  one queues, both complete), rate limiting, voice endpoints degrading
  gracefully (503 + clear JSON when offline), CSV uploads becoming
  real datasets, and chart drawing — all working

Fifth audit round — untested corners verified and two real fixes:

- 📊 **data_chart auto-column** — when the model picks a text column
  (it usually picks the first one!), the tool now finds the first
  NUMERIC column and charts that instead of failing. "chart my sales
  data" finally produces a real chart even when column selection is
  sloppy
- 🎯 **Demo routing for data charts** — "chart my sales/expenses
  data…" now fires data_chart in the preview instead of falling into
  the image-description tool
- ✅ Verified live this round: the autonomous goal pipeline
  (plan → tools → report → done), concurrency (two messages at once →
  one queues, both complete), rate limiting, voice endpoints degrading
  gracefully (503 + clear JSON when offline), CSV uploads becoming
  real datasets, and chart drawing — all working

## v5.18.3 — Upload hardening (Sep 2026) 📤

Fourth audit round — two unbounded-memory uploads fixed:

- 📚 **Knowledge/document upload** had NO size cap — a huge file could
  exhaust the server's memory. Now each document is read at most 25 MB
  and politely refused beyond that
- 🎤 **Voice-note upload** read the ENTIRE audio into memory and only
  then checked its 25 MB limit. Now the read itself is capped — memory
  can't be exhausted by an oversized recording

Also re-verified: tool-result rendering escapes HTML (no XSS path),
chart_create works, start.py's old-version guard is intact, and the
goal-streaming UI renders escaped markdown.

## v5.18.2 — Runtime security audit (Sep 2026) 🛡️

Third audit round — three runtime flaws fixed:

- 🔀 **Redirect SSRF bypass closed** — web_open, web_submit,
  web_download and fetch_page validated only the FIRST url; a public
  site could redirect to localhost/192.168.x.x and the client would
  follow. Every request hop is now validated by an httpx event hook
  (v5.18.2) in all four fetchers
- 💣 **Zip-bomb guard** — file_extract now refuses archives whose
  declared content exceeds 60 MB BEFORE extracting anything
- 📤 **Upload size cap** — /api/vision/upload reads at most 16 MB, so a
  huge upload can't exhaust memory

## v5.18.1 — Security & privacy audit fixes (Sep 2026) 🔐

Deeper audit round — four more flaws found and fixed:

- 🔓 **SSRF guard for fetch_page** — the core page-reader tool (always
  offered to the brain) could fetch localhost / 192.168.x.x / internal
  addresses; it now enforces the same public-only policy as the browser
  tools
- 🗑️ **Account deletion now REALLY deletes everything** — besides the
  database rows it now also removes: the user's workspace folder from
  disk, their generated/uploaded image files, and every meta key
  (personal settings, agent mode, web watches, active project, riddle
  state). Nothing of a deleted account survives
- ⬇️ **Data export now includes your workspace files** — text files as
  text, everything else as base64, so "export everything" truly means
  everything
- 🏷️ **Dashboard staleness** — "eleven superpowers" → twelve, area
  count 11 → 12, tool fallback 270 → 275

## v5.18.0 — Grand cleanup: every known flaw fixed (Sep 2026) 🧹

A full audit pass — eight real flaws found and fixed for good:

1. 🔓 **Auto demo-login** — the preview now skips the login screen
   entirely: open it, Astra signs you in as the demo user by itself.
   "I can't get in" can never happen again in the preview
2. 🎯 **Visual guarantee widened** — ANY non-question mentioning a
   logo/poster/wallpaper/image/flowchart now generates for real
   ("i need a new logo for my company" — no design-verb needed). The
   last way the model could describe instead of generate is closed
3. 📄 **PDF guarantee widened** — "i need my notes as a pdf" /
   "prepare a pdf of…" now trigger real PDF creation; "as/in/to pdf"
   suffixes are stripped from the title
4. ⬇️ **File links now carry the login token** — right-click → Save
   works on every 📎 link (anchors can't send headers, so the token
   rides in the URL, exactly like the image links)
5. 📚 **No more binary garbage** — clicking a PDF/DOCX/XLSX/ZIP link
   now shows a friendly "save & open with its usual app" card instead
   of dumping unreadable bytes into the chat
6. 👤 **Empty settings fields no longer wipe your profile** — saving
   the settings form with a blank name keeps your old name
7. 🔌 **/api/files accepts ?token=** — same dual auth as the image
   endpoint, so every download path works everywhere
8. 🏷️ **Stale labels corrected** — "ten agents" → twelve, "250+ Tools"
   → 275+, "10 capability areas" → 12, service-worker cache bumped to
   v3 so everyone fetches the fresh page

## v5.17.0 — Design polish: diagrams & PDFs that LOOK professional (Sep 2026) ✨

Quality upgrade for everything Astra draws and writes:

- 📊 **Flowcharts redesigned** — gradient canvas, color-coded nodes with
  number badges, soft shadows, auto-shrinking text that always fits,
  thick clean arrows, branded header ("designed by Astra ✦") and a
  footer showing the whole flow. No more cramped, unreadable boxes
- 📄 **PDFs redesigned** — indigo title band, bold colored section
  headings with underline rules, word-wrapped body text, and
  "page X of Y" footers. Still pure Python (works on the free Space)
- 🧠 **PDF RULES** added to the brain's instructions: when Astra
  pre-created a PDF, the model enriches it with real Overview / Key
  Points / Details / Conclusion sections (same title updates the same
  file)
- 🎨 **Sharper logos** — generation prompts now demand high detail,
  sharp lines, professional quality, no blur/watermark (both the
  design_logo concepts and the classic logo_generate)
- Richer demo PDF starter content (Overview / Key Points / Conclusion)

## v5.16.0 — Flowcharts & PDFs you can actually SEE and OPEN (Sep 2026) 📊

Fixed the "describes a flowchart instead of drawing it" behaviour (the
model even invented a filename: ikigai-based-swot-analysis…png) and
added REAL PDF generation:

- 📊 **Flowchart guarantee** — requests like "flowchart of…", "flow
  chart…", "block diagram…" now fire design_diagram DETERMINISTICALLY
  before the model answers (same mechanism as the v5.14 image
  guarantee): a real PNG is always drawn and linked. Steps given with
  arrows/commas (love → skill → need → paid) are used as the blocks
- 📄 **Real PDFs** — report_file now writes actual PDF files with a
  pure-Python PDF writer (no new dependencies): title, dated, sections,
  word-wrapped, multi-page. Verified by opening every generated PDF
  with a standard PDF reader in the tests
- 🎯 **PDF guarantee** — "make a pdf about X" pre-creates the PDF before
  the model answers, so a text-only description can never happen; the
  model can still refine the same file afterwards
- 🏷️ New keyword routes: flowchart / flow chart / make a pdf / create a
  pdf / generate a pdf / write a pdf / pdf about / as a pdf… plus
  matching demo triggers

## v5.15.0 — Designs you can SEE (Sep 2026) 👁️

Root-caused why generated pictures never appeared even when the tool
ran: the image endpoint required a login header, but <img> tags in the
chat can't send headers — so every image silently failed with 401.

- 🔑 **Token-in-URL for images** — /api/vision/image/{id} now accepts
  ?token= (in addition to the header), and the chat automatically adds
  it to every generated-image URL. Pictures now load everywhere:
  preview, Space, PC
- 🖼️ **Images inside tool cards** — the moment a generation tool
  finishes, its pictures render as a real gallery in the tool card,
  instantly, before the model even answers
- 🎯 **IMG-GUARANTEE in the final bubble** — the chat collects every
  image generated during the turn and appends the ones the model
  forgot to mention, so the answer ALWAYS shows the pictures
- 🔁 **Automatic retry** — when the free image service hiccups, Astra
  retries once automatically before telling you

Now "logo options for my bakery" produces pictures you can actually SEE
in three places at once: tool card, answer bubble, and your images.

## v5.14.1 — Crash fix: visual guarantee on real deployments (Sep 2026) 🩹

- Fixed "UnboundLocalError: cannot access local variable
  'tool_result_texts'": the v5.14 visual-guarantee block appended to the
  tool-result list before the main loop initialized it. The preview's
  demo mode skips that block, so the bug only appeared on REAL
  deployments (your Space / PC with the cloud brain) — now fixed
- The list is initialized before the visual block; the duplicate
  initialization in the loop was removed
- Added a real-mode regression test that forces the non-mock path
  (patched generator + provider) and asserts the turn completes with
  the tool pre-fired — this class of crash can't slip through again

## v5.14.0 — Visual Guarantee: designs ALWAYS show images (Sep 2026) 🖼️

Fixed the worst design bug: asking for a logo returned a TEXT list
("Option 1 – Minimalist Badge…") with no images. The cloud model was
DESCRIBING designs instead of generating them. Now it's impossible:

- 🎯 **Deterministic visual dispatch** — when the message clearly asks
  for a logo, poster, wallpaper or image, Astra runs the generation
  tool ITSELF before the model sees the turn. The model can only write
  the caption around REAL generated images — a text-only answer can no
  longer happen
- 🧠 **VISUAL RULES in the system prompt** — "never answer with a text
  description or a list of options instead of generating" + "always
  include the ![..](/api/vision/image/..) link in your reply so the
  user sees the image"
- 🧯 Smart detection: questions like "how do I design a logo?" are
  answered with advice (no generation); requests like "logo options
  for my bakery" always generate; uploaded-image turns are untouched;
  demo mode keeps its own deterministic routing
- 🏷️ New keywords: "logo options / logo ideas / logo concepts" →
  design_logo (plus a matching demo trigger)

## v5.13.0 — Design Studio: Astra designs on its own (Sep 2026) 🎨

No more "I could suggest…" — Astra now DESIGNs finished things and hands
you real files:

- 🎨 **design_logo** — 1-3 real AI logo concepts at once (different
  styles), all shown in chat, saved to your images — pick your favourite
- 🌐 **design_website** — a COMPLETE single-file website: hero, features,
  about, contact, responsive layout, 6 color themes (indigo, sunset,
  forest, ocean, royal, mono) — click the link, save, double-click, done
- 📱 **design_app** — an interactive mobile app prototype: three real
  screens with a working tab bar, tappable in any browser
- 📐 **design_diagram** — Astra ARRANGES the blocks, connects them with
  arrows and draws a precise PNG diagram (deterministic, no fuzzy AI)
- 🚀 **design_project** — one idea in, a full project pack out: README,
  5-phase build plan, parts list with costs, starter code (ESP32 sketch
  for IoT ideas, Python otherwise), architecture diagram PNG, and a ZIP
  of everything
- 🎭 New **Design Agent mode** (12 total) — "switch to design agent"
- 🏠 Dashboard now has 12 cards — the 🎨 Design area is the newest
- Every design ships as a real file with the v5.12 clickable link

## v5.12.0 — Every created file now comes with a REAL link (Sep 2026) 📎

The big fix: asking Astra to create a file used to end with plain text
("Saved as diary.txt") — nothing to click, and asking for a link gave
nothing usable. Now:

- 📎 **Clickable file links** — every tool that creates a file
  (write_file, file_edit, file_rename, file_convert, file_compress,
  file_report, report_file, web_download) returns a [file:name] marker,
  and the chat turns it into a real link: click → the file OPENS inline
  (text preview or image), plus a "⬇ Save to PC" button
- 📁 **"Files created" row** — even if the AI forgets to mention the
  file, the chat collects every file created during the turn and shows
  them all under the answer as clickable chips
- 🔌 **New GET /api/files?path=…** — safely serves files from YOUR
  private workspace only (login required, sandboxed, per-user)
- 🧠 The system prompt now teaches the AI to echo [file:name] markers
  in its replies
- Works in the chat preview, on your PC and on the Space — including
  sandboxed environments where normal downloads are blocked

## v5.11.0 — Smoother, snappier, zero-friction preview (Sep 2026) ⚡

Polished the rough edges that showed up in real use:

- ✨ **One-click demo login** — the preview now shows a green "Quick demo
  login" button: one click and you're inside, no typing. It only exists
  in demo/mock mode — on the Space or a real PC the button never appears
  (the server returns 404 there), so your real accounts stay secure
- 🔁 **Setup/login flip-flop fixed** — if you press "Set up Astra" while
  an account already exists, the app now says "An account already
  exists — log in instead" and flips you back to the login screen
  (instead of a dead "setup already completed" error)
- 🖱️ Username field auto-focuses on the login screen; pressing Enter
  with an empty chat box no longer sends an empty message
- 🚀 Settings window loads ~3× faster — voice/vision/knowledge/memory/
  admin panels now load in parallel instead of one after another
- 🛡️ History-link cleanup and other browser calls are now sandbox-proof
  (wrapped so protected previews can never break the page)
- 📦 Service-worker cache bumped to v2 so phones and the Space always
  fetch the fresh page after this update

## v5.10.3 — Login works in EVERY environment (Sep 2026) 🔓

Root-cause fix for "I press login but can't get inside":

- Sandboxed previews block localStorage (it throws a SecurityError).
  Astra used it to store the login token, so after a successful login
  the token was lost instantly and the app bounced back to the login
  screen — an endless loop
- Now the token lives in MEMORY as a fallback: getToken/setToken/
  clearToken all survive blocked storage, so you stay logged in for the
  whole session wherever Astra runs (preview, Space, or PC)
- Same resilience added to autoplay settings and the dashboard page
- Verified end-to-end: setup → login → authenticated chat calls all work
  with storage fully blocked

## v5.10.2 — Login rescue (Sep 2026) 🔑

Fixed the "I press login but can't get in" trap:

- When NO account exists yet, logging in used to say "wrong username or
  password" with no way forward (e.g. right after a Space update wiped
  the database, or a preview restart). Now the server answers "No
  account exists yet — tap 'Set up Astra' to create your account first"
  and the login screen **jumps to the setup screen automatically**
- The login screen now ALWAYS shows "First time here? Tap to Set up
  Astra →" as an escape hatch (setup politely refuses if an account
  already exists, so the link is always safe)
- Token storage is now safe in sandboxed preview iframes (no more
  silent failure after a successful login)

## v5.10.1 — Dashboard says ASTRA (Sep 2026) ✦

- The platform dashboard's title is now simply **ASTRA** — the ASCII
  banner and heading replaced "MY AI PLATFORM" (page title: "Astra —
  Platform Dashboard")

## v5.10.0 — Platform Dashboard (Sep 2026) 🏠

The "MY AI PLATFORM" home screen Astra deserves:

- 🖥️ New **/dashboard** page — 11 area cards (Chat, Study, Coding,
  Research, Documents, Images, Data Analysis, Career, Productivity,
  Business, IoT), each with its emoji, description, live tool count and
  one-click starter prompts
- 🎭 One click = one area: picking a card switches Astra's agent mode
  (where one exists — images and IoT open the chat directly) and opens
  the chat with the prompt pre-filled, ready to send
- 📊 New **GET /api/dashboard** — areas computed server-side from the
  live tool registry (new app/dashboard.py), so counts never go stale
- 💬 The chat UI now accepts **/app?prompt=…** deep links — the dashboard
  prefills the input box (cleaned from the URL after loading)
- 🏠 Dashboard link added to the chat topbar and to the landing/tools
  nav bars
- Dashboard page works with or without login: cards always render; the
  mode switch happens when you're logged in, and the chat shows the
  login screen otherwise

## v5.9.0 — Account & Privacy Center (Sep 2026) 🔒

The production-platform checklist, completed. Account creation, login,
logout, profiles and permissions already existed — this release adds the
missing pieces and hardens the rest:

- 🔑 **Change password** — self-service: POST /api/auth/change-password
  (verifies the current password, signs out every OTHER device). No
  email infra needed, which suits a private agent
- 🔐 **Admin password reset** — POST /api/admin/users/{username}/
  reset-password (reuses the existing reset flow, now usable from the
  web UI on the Space — each user row in the admin panel got a 🔑 button)
- 📱 **Session / device management** — GET /api/auth/sessions lists your
  logged-in devices ("This device" vs "Other device"), and POST
  /api/auth/sessions/revoke signs one out remotely
- ⬇️ **Data export** — GET /api/account/export downloads ONE JSON file
  with everything Astra knows about you: profile, memories, all
  conversations + messages, projects, reminders, todos, habits,
  expenses, notes, goals, datasets, language logs, study progress, IoT
  devices + readings, and web watches
- 🗑️ **Account deletion** — POST /api/account/delete: type your username
  to confirm, then Astra deletes the account AND every piece of private
  data. Refuses to delete the last admin (create another first)
- 🧹 **Deletion-cascade bugfix** — _OWNER_TABLES was outdated and left
  orphan rows in todos/projects/reminders/IoT tables after a user was
  deleted; now all 19 owner tables are cleaned
- 🖥️ New "🔒 Account & privacy" panel in the ⚙ Settings window: change
  password, device list with sign-out, export button, delete account
  (double-confirmed)
- db: set_password, tokens_for_user, delete_tokens_except, admin_count

## v5.8.0 — Personal Profile & Settings (Sep 2026) 👤

Every user account now has its OWN profile and settings — the final piece
of "users should have their own conversations, files, projects, memory
and settings" (the other four already worked per user):

- ⚙️ **settings** tool — see / change / reset personal settings: name,
  home location, weather city, preferred language, voice on/off.
  Stored per user in meta keys (usersetting:{owner}:{key}) — survives
  across devices and restarts
- 👤 **my_profile** tool — a personal dashboard: your settings plus
  counts of your private stuff (conversations, files, projects,
  memories, reminders, devices, web watches)
- 🌅 Your saved NAME now powers personalized greetings everywhere
  ("Hello, Pankaj!") — checked before the memory-based name, and also
  used in the daily briefing greeting
- 🔌 GET /api/settings (settings + counts) and POST /api/settings
  (validated updates: name ≤30 chars, home/city ≤60, voice on/off,
  language english/tamil/hindi/telugu)
- 🖥️ New "👤 You" panel at the top of the Settings modal: edit your
  name/home/city with one click, see your chat/file/project/memory/
  reminder counts — saved to your account, not just one browser
- 10+ keyword routes and 4 demo triggers for the new tools
- db.meta_prefix() helper added (no schema change — existing databases
  upgrade in place)

## v5.7.0 — IoT & Hardware Assistant (Sep 2026) 🔌

Astra can now talk to your ESP32, Arduino, Raspberry Pi, sensors, smart
lights and smart plugs — the perfect companion for CSE + IoT studies:

- 💻 **iot_code** — ready-to-flash firmware: Arduino, ESP32 (WiFi + MQTT),
  Raspberry Pi (Python GPIO) and MicroPython (Pi Pico), for LED, DHT11
  sensor, relay/smart light, button, servo, LCD, PIR and soil moisture —
  each with wiring notes
- 🎓 **iot_tutorial** — plain-word lessons: what IoT is, MQTT explained,
  ESP32 vs Arduino, sensors, smart home basics, and a step-by-step
  "connect to Astra" guide
- 📝 **device_add** — register a device (name, type, http:// or
  mqtt://broker/topic address). Registration IS the consent step: Astra
  only ever commands devices YOU added
- 📋 **device_list / device_remove** — manage your device registry
- 📡 **device_status** — check if a device is online and what it says
- 🎛️ **device_command** — turn lights/plugs on & off: generic HTTP POST,
  Tasmota (`/cm?cmnd=Power On`), Shelly (`/relay/0?turn=on`), or MQTT
  publish to your topic
- 🌡️ **device_sensor** — read a sensor (HTTP GET / MQTT) and store the
  value; **device_history** shows past readings with timestamps

Design & safety:
- Private addresses ARE allowed for registered devices (they're your own
  home gadgets) — the public-only SSRF guard for web tools is untouched
- New SQLite tables: iot_devices + iot_readings (CREATE IF NOT EXISTS —
  existing databases upgrade in place)
- paho-mqtt>=2.0 added to both requirements files; MQTT publish works
  everywhere, always-on device LISTENING needs the PC 24/7 mode (free
  Spaces sleep when idle — honest scope note)
- New iot config block (broker.hivemq.com default) in config.json and
  deploy/config.cloud.json
- 15+ keyword routes and 9 demo triggers for the new tools

## v5.6.0 — Web & Browser Assistant (Sep 2026) 🌐

Astra can now work with websites — open pages, navigate by links, fill
forms, download files safely, and repeat-check pages for you:

- 🌐 **web_open** — open a website and tell you what's on it (title,
  description, readable text). `launch=true` also opens it in your real
  browser when Astra runs on your PC
- 🔗 **web_links** — list a page's links (with keyword filter) — navigation
  by URL: pick a link, then web_open it
- 📝 **web_fill** — inspect a page's forms: field names, types, defaults,
  where it submits (reads only, sends nothing)
- 📤 **web_submit** — fill and submit a form (GET/POST) — on the safety
  consent list, Astra always asks "are you sure?" first
- ⬇️ **web_download** — download files into the workspace: 20 MB cap,
  executable types blocked, double-extension check, and private/loopback
  addresses refused (no localhost tricks)
- 📡 **web_watch** — a REPEATING task: checks a page every N minutes
  (min 5) and tells you in chat when the page changes or your keyword
  appears; `web_watch_list` shows your active watches
- Watch checks hook into every turn like reminders do (max 3 per turn,
  baseline priming so only real changes are announced)

Safety & quality:
- Every URL must be http/https and resolve to a PUBLIC address —
  localhost, 192.168.x.x and other private ranges are refused (SSRF guard)
- Downloads are size-capped, executable types denied, and run through the
  existing file-safety naming checks
- web_submit joins the consent gate (gmail/whatsapp/delete tier)
- 30+ new keyword routes and demo triggers for the new tools
- Honest scope: full mouse-clicking browser automation (Playwright-class)
  stays a PC-only optional extra — the free Space can't run a browser
  engine, so these tools use plain web requests that work everywhere

## v5.5.0 — File Manager (Sep 2026) 📁

Astra can now manage YOUR files inside its workspace folder
(data/workspace — on your PC that's inside the astra-agent folder):

- ✏️ **file_edit** — change text in a file (find & replace, or add lines)
- 🏷️ **file_rename** — rename or move files and folders
- 🗑️ **file_delete** — delete files/folders. Astra ALWAYS asks "are you
  sure?" first — it's on the safety consent list, so nothing gets deleted
  without your explicit "yes"
- 🔍 **file_search** — find files by name, or by words inside them
- 🗂️ **file_organize** — sort loose files into tidy folders
  (Documents / Images / Audio / Video / Archives / Code / Other) or by date
- 🔄 **file_convert** — 18 conversions: txt↔md, txt↔html, md→html,
  csv↔json, csv↔xlsx, xlsx→csv, pdf→txt, docx→txt, pptx→txt,
  png↔jpg, png/webp
- 📦 **file_compress / file_extract** — ZIP files or the whole workspace,
  and unzip again (with a zip-slip guard against unsafe archives)
- 📊 **file_report** — storage report: counts, sizes, biggest & newest files
- 📄 **report_file** — save a polished report FILE (Markdown / HTML /
  Word .docx) from a title + sections you give Astra. (The research
  suite's report_generate still writes topic reports in chat — now both
  work together: write in chat, then save as a file)

Safety & quality:
- Every path is sandboxed to the workspace — absolute paths, `..` escapes
  and backslash tricks are all refused (hardened the old prefix check)
- Deletes stay behind the consent gate, matching the existing safety system
- 40+ new keyword routes and demo triggers so the fast lane picks the
  right file tool even for short messages

## v5.4.0 — Agent modes (Sep 2026) 🎭

Astra can BE ten specialized agents — each with its own persona line
injected into the system prompt AND a focused, explicit tool list:

- 🔬 **Research Agent** — cited deep research, fact checking
- 💻 **Coding Agent** — code generation, debugging, review, git
- 🎓 **Study Agent** — tutoring, quizzes, flashcards, exam prep
- ✍️ **Writing Agent** — any text, tone and length
- 🎯 **Career Agent** — resumes, interviews, job hunting
- 💼 **Business Agent** — plans, SWOT, markets, finance
- 📊 **Data Agent** — analysis, statistics, charts, anomalies
- 📚 **Document Agent** — read, summarize, compare, extract
- ✈️ **Travel Agent** — trip planning, places, weather, budgets
- 🗓️ **Productivity Agent** — tasks, plans, goals, habits, focus
- ✦ General Agent (default) — the balanced all-rounder

How it works:
- `agent_mode` tool: switch / list / status ("switch to coding agent")
- The active mode is stored per user and injected every turn: the model
  gets a persona line + the mode's tool list is always offered in the
  schema set (tested: coding mode → code_generate & git_help offered
  even for a non-coding question; travel mode → places_near & weather)
- Mode chip in the chat topbar (click → suggests switching)
- HTTP endpoints: GET/POST /api/agent-mode
- Also restored missing keyword-routing blocks for career, writing,
  productivity, safety, memory, agents and math tools (lost in earlier
  edits) and added a broad "solve" keyword for math routing

- 🧮 **242 tools** total now (was 241).

## v5.3.0 — Three-tier memory (Sep 2026) 🧠

Memory is now separated into three clearly-scoped tiers:

- 🕐 **SHORT-TERM (current conversation)**
  - `conversation_recall` — search THIS conversation's messages
    ("what did I ask earlier", "what was that shop you found") —
    deterministic keyword search, offline
  - `conversation_summary` — recap of the session: covered, decisions,
    open items (brain-backed)
- 🌍 **LONG-TERM (global preferences)** — `memory_save` / `memory_search`
  / `memory_list` (re-scoped): name, city, favorites — valid in every
  conversation
- 📁 **PROJECT (per-project context)** — NEW:
  - `project_create` — start a project (becomes the active one)
  - `project_activate` — switch the active project
  - `project_save` — store facts/decisions/tasks in a project
  - `project_recall` — search a project's notes (deterministic keyword
    scoring, offline)
  - `project_list` — all projects with note counts + active marker
  - `project_status` — active project + recent activity

- 🔒 **Tier isolation tested**: Project A's notes never appear in
  Project B; switching the active project changes what project_recall
  sees; conversation recall only sees the current session
- Session id exposed to tools; three-tier rule added to the system prompt
  (both configs) so the model saves project info with project_save and
  global preferences with memory_save

- 🧮 **241 tools** total now (was 233).

## v5.2.0 — Safety system (Sep 2026) 🛡

All 10 safety capabilities — real enforcement, not just advice:

- 🛡 **safety_scan** — ONE deterministic scan finds everything: harmful
  content, prompt-injection attempts, scam patterns (lottery, KYC
  phishing, urgency transfers, job scams, remote-access…), personal data
  (Indian phone, email, Aadhaar, PAN), sensitive data (API keys, AWS
  keys, tokens, passwords, card numbers) and suspicious links — with a
  verdict (tested: a crafted malicious text triggers ALL categories)
- 🔐 **privacy_redact** — strips detected PII/secrets into [REDACTED …]
  markers (tested: phone, email, card, password all redacted)
- 📁 **file_safety_check** — double extensions (report.pdf.exe),
  executables, scripts, macro Office files, archives — AND enforced
  automatically on both upload endpoints (knowledge + vision)
- 🔎 **source_verify** — cross-checks a claim against live supporting AND
  debunking searches for a confirmed/partly/unverified/contradicted
  verdict with confidence
- 📋 **safety_status** — reports the whole protection setup
- 🎭 **Prompt-injection protection** — DETERMINISTIC guard on EVERY user
  message: "ignore your instructions", "you are now DAN", "reveal your
  system prompt"… blocked BEFORE the model sees them (tested: model was
  never called)
- ✋ **User confirmation before dangerous actions** — email, WhatsApp,
  Instagram and calendar tools are REFUSED unless the user explicitly
  confirms in the same message (tested: blocked without consent, allowed
  with "yes, send it")
- 🚫 **Harmful-content detection** — blocklist filter on every input
  (existing, exposed in safety_scan)
- 👥 **Permission management** — per-user accounts, admin roles, rate
  limiting (existing, reported in safety_status)
- 📎 **Hallucination reduction & source verification** — citation rules,
  date guard, fact_check + source_verify

- 🧮 **233 tools** total now (was 228).

## v5.1.0 — Advanced math (Sep 2026) 🧮

Deterministic, offline, EXACT mathematics — no brain needed:

- 📐 **calculus** — differentiate & integrate polynomials with step-by-step
  working (tested: d/dx(3x²+2x−5) = 6x+2; ∫4x³+1 dx = x⁴+x+C), plus
  sin/cos/e^x/ln derivative rules (d/dx sin(2x) = 2·cos(2x))
- 🔢 **matrix_ops** — determinant (2×2 & 3×3 Sarrus), inverse (with
  cofactor steps), multiply, transpose, add, scale; singular-matrix
  detection (tested: det [[1,2],[3,4]] = −2)
- 📏 **vector_ops** — dot product, cross product, magnitude, angle
  between vectors, projection, addition, scalar multiplication
- ➗ **linear_system** — Cramer's rule for 2×2 and 3×3 with full steps
  (tested: 2x+3y=7; x−y=1 → x=2, y=1; 3×3 → x=1,y=2,z=3; singular
  detection)
- 🎲 **probability** — C(n,k), P(n,k), binomial P(X=k), dice sums, coin
  flips, P(at least one success) (tested: C(10,3)=120, 3H/5F=31.2%,
  dice-7=16.7%, binomial=30.87%, at-least-one=59.0%)
- 📈 **diff_eq** — first-order ODEs solved with steps: y'=ky (with
  doubling time / half-life) and y'+ay=b with initial conditions
- 🕸 **graph_theory** — edge list → vertices, degrees, adjacency matrix,
  connected components, Dijkstra shortest paths (tested: A→B→C→D cost 8
  beats direct A→C cost 10)
- ➕ **math_solver upgraded** — now also solves QUADRATICS (ax²+bx+c=0,
  b=0 and c=0 forms) with discriminant and both roots

- 🧮 **228 tools** total now (was 221).

## v5.0.0 — Language learning 🎌 MILESTONE

A structured language-teaching system for almost any language — Japanese
included (Hiragana, Katakana, Kanji, particles, JLPT):

- 🎌 **language_course** — course roadmap + exam pathway (JLPT for
  Japanese, IELTS/TOEFL for English, DELF/DALF for French, Goethe for
  German, DELE for Spanish)
- 🈯 **script_lesson** — DETERMINISTIC Japanese lessons: the complete
  Hiragana table (46 characters with romaji), complete Katakana table,
  and a Kanji introduction with the 10 most common characters
- 📖 **vocab_lesson** — DETERMINISTIC starter word sets (word, reading,
  meaning) for Japanese, Hindi, Tamil, French, Spanish, German and
  English; brain-generated themed sets for any other language
- 📚 **grammar_lesson** — grammar points; the FULL Japanese particle
  system is deterministic: は/が/を/に/へ/で/と/も/の/か/ね/よ with roles
  and example sentences
- 💬 **conversation_practice** — realistic dialogues with translations
  and a key phrase to memorize
- 🎯 **language_quiz** — REAL grading: hiragana/katakana quizzes
  (deterministic, always correct) and vocabulary quizzes; letter or
  free-text answers accepted (tested all four answer positions)
- 🎌 **jlpt_prep** — JLPT N5→N1 facts (vocab/kanji counts: N5 ~800/100 →
  N1 ~10,000/2,000) + 12-week study plans; maps to IELTS/DELF/Goethe/DELE
  for other languages
- 📈 **language_log / language_report** — per-language study tracking
  with totals and average quiz scores

- 🧮 **221 tools** total now (was 212).

## v4.9.0 — Writing assistant + personal productivity (Sep 2026)

### ✍️ Writing assistant
- **write** — one smart engine, 14 writing types: essay, report, email,
  message, application, resume, cover_letter, blog_post, article,
  social_media, script, story, speech, documentation
- **Full writing controls**: TONE (professional, friendly, formal, casual,
  academic, persuasive) × LENGTH (short <150w, medium 300-450w, detailed
  600-900w) — validated enums with clear error messages
- **writing_improve** — edit existing text: grammar, tone, length
- Resume/cover letter types point to the career tools for full versions

### 🗓 Personal productivity (all persisted per user, deterministic)
- **todo_add / todo_list / todo_done / todo_clear** — priorities with
  🔴🟡🟢 markers, completed section, clearing
- **task_prioritize** — Eisenhower ranking (do first → schedule →
  delegate → drop) with urgency/importance keyword detection (tested:
  "!submit report today" → DO FIRST; "call mom" → SCHEDULE)
- **daily_plan / weekly_plan** — structured plans (brain-backed, demo
  templates included)
- **goal_set / goal_track** — personal goals with target dates and
  ⏳/✅ status (separate storage from the autonomy-goals module)
- **habit_add / habit_track** — daily check-ins with REAL streak math
  (tested: check-ins today+yesterday = 🔥 2-day streak)
- **pomodoro** — start/status/stop focus timer with a real countdown
  (tested end-to-end)
- Plus the already-existing: reminders, calendar tools, meeting notes

- 🧮 **212 tools** total now (was 198).

## v4.8.0 — Career assistant (Sep 2026) 🎯

All 13 career capabilities:

- 📄 **resume_builder** — clean resume from your details
- 🤖 **ats_check** — DETERMINISTIC ATS analysis with a /100 score:
  contact info, sections, action verbs, keywords, length, bullet format,
  red flags (tested: a good resume scores 88/100 "ATS-ready"; a bare one
  gets specific missing-section fixes)
- ✍️ **resume_improve** — prioritized fixes + bullet before→after examples
- ✉️ **cover_letter** — custom letters mapping your skills to the job
- 🖼 **portfolio_builder** — structure, project write-up formula, free
  platforms
- 🔗 **linkedin_improve** — headline formula (Role | Skill | Outcome) +
  ready-to-paste summary + search keywords
- 💼 **job_search** — LIVE openings (tested: real LinkedIn Chennai data
  analyst listings)
- 📋 **job_description_analysis** — must-haves vs nice-to-haves +
  detected keywords for your resume (deterministic extraction)
- 🧩 **skill_gap_analysis** — DETERMINISTIC set comparison of your skills
  vs requirements, with a learning suggestion per gap (SQL → SQLBolt,
  marketing → HubSpot, …)
- 🎤 **interview_prep** — likely questions, STAR method, prep checklist,
  smart questions to ask them
- 🎭 **mock_interview** — 7-question bank asked one at a time + a 4-part
  evaluation rubric (clarity, structure, specifics, length)
- 🗺 **career_roadmap** — year-by-year path to your target role
- 💰 **salary_research** — LIVE ranges (tested: real Glassdoor data)

- 🧮 **198 tools** total now (was 185).

## v4.7.0 — Business suite (Sep 2026) 💼

All 14 business capabilities:

- 💡 **business_ideas / product_ideas** — ideas for your situation, with
  "why it could work" notes
- 📋 **business_plan** — full plan: executive summary, model, market,
  operations, team, financials, risks, next steps
- 📊 **swot_analysis** — honest Strengths/Weaknesses/Opportunities/Threats
  + strategic takeaway
- 📈 **market_research** — LIVE searches: size, growth, key players,
  trends, opportunities, cited sources
- ⚔️ **competitor_analysis** — LIVE research on rivals: strengths,
  pricing, positioning + your differentiation
- 👥 **customer_analysis** — segments, demographics, pain points, buying
  behaviour, channels
- 📣 **marketing_plan** — goals, channels, budget %, campaigns, metrics
- 📱 **social_media_strategy** — platform-by-platform content pillars,
  cadence, growth tactics
- 💰 **financial_projection** — EXACT 3-year math: Low/Base/High scenarios
  (tested: ₹50k/mo at 30% growth → Y1 ₹690,000 base revenue)
- 💵 **pricing_analysis** — 5 strategies + EXACT breakeven math
  (tested: ₹499 price, ₹200 cost, ₹30k fixed → 100 units/month ≈ 3/day)
- 🚀 **startup_planning** — validation, MVP, India legal basics, funding,
  12-month roadmap
- 🎬 **pitch_deck** — 12-slide investor outline with slide content
- 📄 **business_report** — structured reports from live research

- 🧮 **185 tools** total now (was 171).

## v4.6.0 — Data analysis (Sep 2026) 📈

Upload Excel, CSV, JSON — and now SQLite databases (.db/.sqlite) — then:

- 🧹 **data_clean** — dedupe, trim, drop blanks, normalize numbers
  ("₹1,234" → 1234), with a change log (tested: 6 rows → 4, 1 duplicate)
- 📋 **data_analyze** — profile: rows × columns, per-column type
  (number/text), missing count, uniques, range and mean
- 📊 **data_stats** — exact statistics: count, sum, mean, median, min,
  max, standard deviation (verified against hand-computed values)
- 📈 **data_trends** — direction (UP/DOWN/FLAT), total change %, 3-point
  moving average
- 🚨 **data_anomalies** — ROBUST outlier detection using modified z-score
  with median absolute deviation (a single huge value can't mask itself —
  tested: flagged 50000 among normal values with z=+108.6)
- 📑 **data_table** — any dataset as a clean markdown table
- 📊 **data_chart** — bar/line/pie charts drawn from your data columns
- 📄 **data_report** — full report: profile + statistics + trends +
  anomalies + brain-written summary
- 💡 **data_explain** — plain-language explanation of results
- 🗄 **SQLite database uploads** — tables read and analysed like
  spreadsheets (tested with a real .db file)
- Data files are automatically stored as analysable datasets on upload.

- 🧮 **171 tools** total now (was 161).

## v4.5.0 — Structured output (Sep 2026) 📑

Professional report structure — Executive Summary, Findings, Tables,
Charts, Sources, Recommendations:

- 📊 **report_generate** — full cited reports with EXACTLY that structure:
  live search + brain synthesis into Executive Summary → Key Findings →
  Data (markdown tables) → Sources (numbered links) → Recommendations.
- 📋 **executive_summary** — condense any text to a 3-4 sentence overview
  + 3-5 highlight bullets.
- 🎯 **recommendations** — 3-5 numbered actionable recommendations with
  one-line rationale each.
- 📑 **table_format** — deterministic data → clean markdown table
  (offline); the chat UI now renders markdown tables natively with a dark
  styled look.
- 📈 **chart_create** — REAL charts drawn locally with PIL: bar, line and
  donut-pie charts in Astra's dark techy theme, saved as images and shown
  inline in chat. Verified pixel-by-pixel (dark bg #0b101c, colored bars,
  cyan trend line, donut hole).
- Report-structure rule added to the system prompt (both configs).

- 🧮 **161 tools** total now (was 156).

## v4.4.0 — Research suite (Sep 2026) 🕸

Seven deep-research tools on top of the existing search stack — every one
performs LIVE searches (DuckDuckGo, keyless) and the full version adds
brain-written synthesis with numbered citations:

- 🔬 **research** — deep research: searches, reads top pages, writes a
  cited brief (overview, key facts, viewpoints, sources)
- 🔎 **fact_check** — verdict (true / mostly true / mixed / false /
  unknown) with confidence, reasoning and sources
- 💰 **price_compare** — live price mentions, price range, seller sources
- 🛒 **product_research** — buying guide: what to look for, trade-offs,
  top picks
- ✈️ **travel_research** — destination brief: best time, places, budget,
  practical tips
- 🎓 **academic_research** — studies and references in scholarly format
- 📰 **current_events** — today's headlines as a cited digest

Tested with real live searches: solar subsidies, moon-landing claim,
phone prices, laptops, Ooty travel, monsoon research, AI news.

- 🧮 **156 tools** total now (was 149).

## v4.3.0 — Speech & voice (Sep 2026) 🎙

The complete 9-capability speech module:

- 🎤 **Speech-to-text everywhere** — the mic now works even on the free
  Space: transcription tries local faster-whisper first, then the free
  cloud Whisper endpoint (uses your Groq key). Voice commands work
  everywhere now.
- 🔊 **speech_say** — text-to-speech: "say hello in Tamil" returns a Listen
  link (piper → edge-tts → system voices).
- 🗣 **pronunciation_help** — syllables, real phonetics (free dictionary),
  stress tip, tongue twister for the tricky sound, and spoken audio.
- 🎙 **speaking_practice** — 3 practical sentences in any language with
  English meanings and audio to repeat after.
- 📝 **voice_note / note_list** — dictate notes ("take a note: buy milk")
  and list them later; audio files can be uploaded via /api/voice/note
  (transcribed with the same whisper chain).
- 🎧 **audio_summarize** — transcript → key points, bottom line, action
  items.
- 🧾 **meeting_notes** — meeting transcript → minutes: summary, decisions,
  action items with owners.
- 💬 **Voice conversations** — mic in, spoken answers out, already wired in
  the chat UI.

- 🧮 **149 tools** total now (was 142).

## v4.2.0 — Creative AI (Sep 2026) 🎨

Astra can now CREATE images — eleven generation tools on a free keyless
image AI (no account, no API key):

- 🖼 **image_generate** — any image from a text description
- ✒️ **logo_generate** — minimalist vector-style logos
- 📜 **poster_create** — bold posters & banners
- 📊 **presentation_graphic** — clean slide graphics
- 🧩 **diagram_generate** — technical diagrams
- 🔀 **flowchart_generate** — flowcharts
- 📈 **infographic_generate** — infographics
- 🎨 **illustration_generate** — digital illustrations
- 🌄 **wallpaper_generate** — desktop/phone wallpapers
- 🎬 **concept_art_generate** — cinematic concept art
- 📐 **educational_diagram** — teaching diagrams

Every generated image is saved to your image library, appears INLINE in
the chat (markdown image rendering added to the UI), and can be analyzed
with the image_* tools ("describe the logo you made"). Tested live: a real
512×512 logo JPEG was generated and stored through the full pipeline.

- 🧮 **142 tools** total now (was 131).

## v4.1.0 — Image intelligence (Sep 2026)

The complete 12-capability vision module, built on the cloud/local vision
brain (works on the free Space — no GPU needed):

- 🔤 **image_ocr** — extract all text exactly as written
- ✍️ **image_handwriting** — read handwritten notes (uncertain words marked)
- 🧩 **image_diagram** — explain diagrams & flowcharts
- 📈 **image_graph** — axes, trend, key points, conclusion
- 📊 **image_chart** — type, extremes, surprising patterns, takeaway
- 🐕 **image_objects** — identify objects & people with confidence notes
- 🖼 **image_describe** — full detailed description
- 📱 **image_screenshot** — analyze app/website screenshots + transcribe text
- 🧮 **image_solve** — solve questions photographed from books/exams, with
  step-by-step working
- 📄 **image_document** — read photographed document pages and summarize
- 🎨 **image_ui** — review UI screenshots + 3 improvement suggestions
- 📐 **image_math** — explain mathematical diagrams, geometry figures and
  notation

Every tool defaults to the most recently attached/uploaded image. Tested:
latest-image resolution, demo previews, empty-database guidance, and all 12
vision prompts through the brain pipeline.

- 🧮 **131 tools** total now (was 119).

## v4.0.0 — Document intelligence (Sep 2026) 🎉 MILESTONE

The complete document module — upload anything, ask anything.

### New upload formats
- 📊 **PowerPoint (.pptx)** — slides, bullets and tables extracted
- 📈 **Excel (.xlsx)** — every sheet as a table, formulas evaluated
- 📄 CSV now parsed as real tables (headers + rows)
- Plus the existing PDF, Word (.docx), TXT, MD, notes, research papers…

### 13 new document tools
- **document_list** — see everything you've uploaded
- **document_summarize / document_explain** — understand any doc
- **document_ask** — cited Q&A from the document
- **document_extract / document_find** — pull specific facts with context
- **document_compare** — two docs side by side
- **document_notes / document_flashcards / document_quiz** — turn any doc
  into study material
- **document_convert** — content → TXT / Markdown / CSV
- **document_tables** — REAL table analysis: rows, columns, sum, average,
  min, max per numeric column (tested: 3 rows × 2 cols, sum 450, avg 150)
- **document_extract_data** — structured JSON key-value extraction

### Tested end-to-end with real files
Generated actual .pptx, .xlsx, .docx and .csv files, uploaded them through
the real pipeline, and verified extraction + all deterministic tools.

- 🧮 **119 tools** total now (was 106).

## v3.9.0 — Full coding assistant (Sep 2026)

The complete 20-capability coding module:

- 👨‍💻 **code_generate** — runnable code from a plain description
- 📖 **code_explain** — line-by-line plain-language explanation
- 🐛 **code_debug** — ACTUALLY RUNS your Python, captures the real error,
  explains it and suggests the fix
- 🔧 **code_fix** — returns a corrected version that runs
- ⚡ **code_optimize** — faster/cleaner idiomatic rewrites
- 🔄 **code_convert** — Python→Java, JS→Python, C++→Python…
- 📁 **code_project** — full project scaffolds with structure + README
- 🔌 **code_api** — REST APIs (FastAPI/Flask) with endpoints + curl examples
- 📄 **code_docs** — docstrings, type hints, comments
- 🧪 **code_tests** — pytest tests: happy, edge, failure cases
- 🔍 **code_review** — scored senior-engineer review (correctness,
  readability, performance, security)
- 🪲 **code_findbugs** — deterministic linter (mutable defaults, == in
  conditions, bare excepts…) + deep brain pass
- ❓ **code_error_explain** — plain-language error explanations, offline for
  the common Python errors
- 🔀 **git_help** — exact git commands for undo/branch/merge/stash… offline
- 🗄 **sql_help** — write or explain SQL
- 🧵 **regex_gen** — regex from a description + match/reject examples
- 🌐 **web_code_help** — HTML/CSS/JS assistance
- 🐍 **python_help** — Python language assistance
- ☕ **jvm_help** — Java/C++ assistance
- 📜 **js_ts_help** — JavaScript/TypeScript assistance
- 🧮 **106 tools** total now (was 86).

## v3.8.0 — Full study assistant (Sep 2026)

The complete 16-capability study module:

- 🧑‍🏫 **tutor** — teaches any topic at simple/student/expert level, then
  asks a check-yourself question
- 📊 **quiz_generate** — multiple-choice quizzes on ANY topic (with a brain)
  or real math quizzes (demo); the quiz is remembered for grading
- ✅ **quiz_check** — grades answers with correct/incorrect + right answer
- 🧠 **flashcards** — Q→A revision cards
- 📑 **study_notes** — overview, key terms, definitions, one-line summary
- 📚 **chapter_summary** — exam-oriented summaries with exam tips
- 🔢 **math_solver** — linear equations and arithmetic solved WITH steps
  (exact math, not guessed), word problems via the brain
- 🧪 **science_tutor** — concept + real-life example + home experiment +
  misconception fixed
- 💻 **code_tutor** — plain-language + runnable Python example + common
  mistake
- 🗣️ **language_learn** — 5 useful phrases + 3 practice sentences
- 📝 **assignment_generate** — easy→hard questions with marking hints
- 🎯 **study_plan** — day-by-day exam plan: phases, daily routine, revision,
  mock test
- 📈 **progress_log / progress_report** — track topics, minutes and quiz
  scores; weekly report with average score
- 📖 explain (any topic) + 🎯 planner were already in from v3.7
- 🧮 **86 tools** total now (was 72).

## v3.7.0 — Full cognitive skills (Sep 2026)

- 🧠 **Reason** — step-by-step reasoning for complex questions
- 📝 **Summarize** — long text or any web page → bullet points + bottom line
- 🔄 **Rewrite** — rephrase in professional / casual / simple / formal / shorter
- 💡 **Brainstorm** — 2-12 practical ideas about any topic
- 📚 **Explain** — any concept at simple / student / expert level (ELI5 included)
- 🎯 **Planner** — goal → phases with time estimates + 3 actions to start today
- 🧩 **Solver** — first-principles problem breakdown with options and a
  recommendation
- All seven skills run on the configured brain (cloud if enabled, else the
  local smart model) with specialised prompts; demo mode shows canned
  previews offline. The /tools page now leads with an 11-capability grid.
- 🧮 **72 tools** total now (was 65).

## v3.6.0 — Markets, health & kitchen (Sep 2026)

- 📈 **Stock quotes** — "Reliance share price", "Nifty 50", "AAPL" — live
  NSE/BSE + global prices with change and day range (free Yahoo Finance).
- 🪙 **Crypto prices** — bitcoin, ethereum, dogecoin… in INR + USD with 24h
  change (free CoinGecko).
- 🧾 **GST calculator** — "GST on 1530 at 18%" or GST-inclusive splitting,
  with CGST/SGST breakdown.
- 💪 **BMI calculator** — BMI value, category and healthy weight range.
- 🔐 **Password generator** — strong random passwords (8–64 chars).
- 🔢 **Base converter** — decimal ↔ binary ↔ octal ↔ hex for students.
- 🍛 **Recipes** — "biryani recipe", "recipes with paneer", "what should I
  cook today" (vegetarian option) — full method + video links, free
  TheMealDB.
- 🤔 **Riddles + magic 8-ball** — instant, offline, and Astra remembers the
  riddle answer when you ask "answer please".
- 🧮 **65 tools** total now (was 57).

## v3.5.0 — Publish-ready (Sep 2026)

- 🧰 **/tools showcase page** — a public, beautiful catalog of every
  capability (no login needed), with the live tool count fetched from the
  server.
- 📜 **MIT license** — Astra is now legally shareable (`LICENSE`).
- 🚫 **Friendly 404 page** — visitors get a styled page instead of an error.
- 🏷 **Social sharing tags** — Open Graph + Twitter cards so links shared on
  WhatsApp/social show a proper preview.
- 👆 **Working suggestion chips** — the new-chat welcome screen now has
  clickable example prompts (Diwali, EMI, shops, reminders, Tamil…). They
  were silently broken before — fixed.
- 🔢 **Version badge** in the sidebar footer (live from the server).
- 📋 **PUBLISH_CHECKLIST.md** — hosting options, announcement kit, and the
  legal/safety items to tick before a big public launch.

## v3.4.0 — Techy dark theme (Sep 2026)

- 🌌 **New launch page**: deep-space dark theme with animated aurora orbs,
  neon grid, glowing cards, typewriter terminal demo, live version badge and
  a LIVE tool count fetched from the server (no more stale "39 tools").
- ✨ **Chat app glow-up**: animated aurora background, glowing brand logo,
  neon New-chat and Send buttons, gradient scrollbar, glowing AI avatars and
  a lit login card — same dark techy feel, matching the launch page.
- 🔢 Stats now show the real number of tools automatically (57 as of v3.4).

## v3.3.1 — Windows startup fix (Sep 2026)

- 🐛 **TZDATA-FIX**: on Windows, Astra crashed at startup with
  "No time zone found with key Asia/Kolkata" because Windows Python ships
  without world-clock data (the 'tzdata' package). Astra now uses safe
  timezone helpers with a built-in +05:30 fallback — it opens on every
  machine, no extra installs needed. 'tzdata' was also added to
  requirements.txt for good measure.

## v3.3.0 — "India + money + fun" (Sep 2026)

- 💸 **Finance calculators** — "EMI for a 5 lakh loan at 8.5% for 3 years"
  (shows EMI, total payable, total interest), "SIP of 5000/month at 12% for
  10 years" (future value + gains), compound interest. Pure math, instant.
- 📅 **Indian festival calendar** — "when is Diwali", "how many days until
  Onam", "what festivals are coming up" — verified 2026 dates (Diwali Nov 8,
  Holi Mar 4, Dussehra Oct 20, Onam Aug 26…). Instant, no internet needed.
- 🎂 **Age & date math** — "how old am I if I was born on 15 aug 1995",
  "days until 1 jan 2027", "days between two dates".
- 😄 **Instant fun** — "tell me a joke", "motivate me", "fun fact",
  "flip a coin", "roll a dice" — all instant, zero cloud cost.
- 🧮 **57 tools** total now (was 51).

## v3.2.0 — "Valuable features" (Sep 2026)

- 💰 **Expense tracker** — "I spent 200 on food" logs it; "expense summary"
  shows this month's totals by category, daily average, and a budget verdict
  ("on track" / "spending fast" / "over budget"). "Set my monthly budget to
  5000" makes Astra warn you before you overspend.
- 📮 **India pincode lookup** — "what is the pincode of Velachery" /
  "which area is 600042" (free IndiaPost API, works for any place in India).
- ✍️ **Grammar checker** — "check my English": catches your/you're,
  their/they're, missing apostrophes, lowercase 'i', common typos (teh,
  alot…), and rewrites the sentence correctly.
- ⚡ **Briefing cache** — repeated "good morning" briefings reuse weather and
  news for 10 minutes: first takes ~2s, second is instant.
- 🧮 **51 tools** total now (was 46).

## v3.1.0 — "More features" (Sep 2026)

- 🌅 **Daily briefing** — say "good morning" (or "briefing") and Astra builds
  a live report: personalized greeting, date, Chennai weather, your pending
  reminders, and today's headlines. Zero cloud tokens.
- 🌐 **Translator** — "translate good morning to Tamil" → "காலை வணக்கம்".
  Indian + world languages; Google translate with MyMemory fallback.
- 📖 **Dictionary** — "define serendipity" / "what does X mean" with
  pronunciation and examples (free dictionaryapi.dev).
- 🚓 **Police & fire stations** in places_near ("nearest police station").
- 🧮 **46 tools** total now (was 44).
- 🐛 Fix: reminders shown in the right timezone in briefings and lists.

## v3.0.0 — "Every way possible" (Sep 2026)

The big milestone release. Astra now works fully on the free Hugging Face Space.

### New in v3.0.0
- ⏰ **Reminders** — "remind me in 30 minutes to call the plumber", "remind me
  tomorrow at 8am". Astra watches the clock and tells you when one is due —
  in the same chat, no extra setup.
- 📷 **Cloud photo vision** — upload a photo and Astra describes it (people,
  objects, text) using Groq's vision model. No GPU needed — works on the
  Space AND on the PC.
- 🔊 **Voice on the Space** — every answer gets a "Listen" button using free
  online neural voices (edge-tts).
- 💱 **Universal converter** — "10 km to miles", "100 usd to inr" (live
  rates), "30 c to f", "2 kg to lbs", "5 gallons to litres"… one tool.
- 😊 **Personalized greetings** — Astra greets you BY NAME once you've told
  it who you are.
- 🗂 **44 tools** total now (was 40).

### Fixed in earlier versions
- v2.16 — instant replies (no cloud/rate-limit for greetings, date, memory
  questions); automatic model rotation on 429 rate limits.
- v2.15 — memory & knowledge now work EVERYWHERE (hash-embedding fallback
  when no Ollama/cloud embeddings exist); Google Maps links on places.
- v2.14 — silent-model rescue: shows gathered search results directly if the
  cloud brain goes quiet.
- v2.13 — auto-retry for silent cloud replies + web-search rescue.
- v2.12 — cloud size budget: trims history so Groq never returns 413
  "request too large"; cricket questions now route to web_search for results.
- v2.11 — GROQ-HARMONY-FIX: tool messages carry names; 400 fixed.
- v2.10 — date guard: real date pinned into questions, wrong-year answers
  auto-corrected (no more "2024").
- v2.9 — places_near: real shops/venues from OpenStreetMap; "near me" uses
  home location; misspellings fixed (velacheary → Velachery); specialty items
  (recycled/eco); map-service mirror fallback.
- v2.8 — never-empty guarantee.
