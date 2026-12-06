"""Astra Agent — Hugging Face Spaces entry point (free Gradio SDK).

HF's free tier no longer allows Docker Spaces, but the FREE Gradio SDK can
host any FastAPI app. This wrapper mounts Astra's FastAPI app inside a tiny
Gradio page (a status card), so everything works on free CPU Spaces:

  /            → Astra's public website
  /app         → the chat application
  /api/*       → the whole REST + SSE backend
  /status      → the little Gradio status card
"""
import os

import gradio as gr

from app.main import app as astra_app

with gr.Blocks(title="Astra Agent") as demo:
    gr.Markdown(
        "# ✦ Astra Agent is running\n\n"
        "Open the **[website](/)** or go straight to the **[chat](/app)**."
    )

# Mount the Gradio card at /status so it never collides with Astra's routes.
# (Gradio >= 5/6 signature: mount_gradio_app(app, blocks, path))
app = gr.mount_gradio_app(astra_app, demo, path="/status")

if __name__ == "__main__":
    # Self-heal the cloud brain first (same logic the desktop runs at startup).
    try:
        import asyncio

        from app import config as cfg_mod
        from app.main import _cloud_autofix

        if cfg_mod.cloud_enabled(cfg_mod.load_config()):
            asyncio.run(_cloud_autofix())
    except Exception as e:  # noqa: BLE001 — never block startup
        print(f"[cloud autofix] skipped ({type(e).__name__})")

    import uvicorn

    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run(app, host="0.0.0.0", port=port)
