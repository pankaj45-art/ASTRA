"""Astra Agent — vision: let Astra see images.

Fully local via Ollama vision models (moondream by default, ~1.7 GB).
  - process_upload(): resize (Pillow), store, and auto-describe the image
  - describe_bytes():  send an image to the vision model, get a description
  - query_image():     ask a follow-up question about a stored image

The vision model is separate from the chat model. Ollama loads it on demand
and unloads the idle chat model automatically (and vice-versa).
"""
import base64
import io
import logging
import uuid
from pathlib import Path

from . import config as cfg_mod

log = logging.getLogger("astra.vision")

MAX_UPLOAD_BYTES = 15 * 1024 * 1024   # 15 MB
MAX_SIDE = 1024                       # resize so the long side <= this
JPEG_QUALITY = 85

DEFAULT_PROMPT = (
    "Describe this image in detail. Cover: the main subject, what is happening, "
    "any people or objects, colors and setting, and any visible text (transcribe it). "
    "Keep the description under 150 words."
)


def uploads_dir(cfg: dict) -> Path:
    return cfg_mod.resolve_path(cfg, "uploads_dir")


def vision_enabled(cfg: dict) -> bool:
    return bool(cfg.get("vision", {}).get("enabled", True))


def vision_model_name(cfg: dict) -> str:
    return cfg.get("vision", {}).get("model", "moondream")


def _resize(data: bytes, max_side: int = MAX_SIDE) -> bytes:
    """Downscale large images (and normalise format to JPEG) to keep
    vision requests small and fast. Returns original bytes if Pillow fails."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=JPEG_QUALITY)
        return buf.getvalue()
    except Exception as e:
        log.warning("image resize failed, sending original: %s", e)
        return data


async def describe_bytes(provider, vision_model: str, data: bytes,
                         prompt: str = DEFAULT_PROMPT) -> str:
    """Ask the vision model to describe raw image bytes. Returns text."""
    b64 = base64.b64encode(data).decode()
    # Resized output is JPEG; if resize failed, sniff the original format.
    mime = "image/jpeg"
    if data[:4] == b"\x89PNG":
        mime = "image/png"
    elif data[:6] in (b"GIF87a", b"GIF89a"):
        mime = "image/gif"
    return await provider.vision_chat(vision_model, prompt, b64, mime)


async def process_upload(db, provider, cfg: dict, name: str, data: bytes,
                         owner: str = "") -> dict:
    """Store one uploaded image and (if possible) auto-describe it."""
    if not vision_enabled(cfg):
        raise ValueError("Vision is disabled in config.json (vision.enabled = false)")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f"Image too large ({len(data) / 1024 / 1024:.1f} MB; max 15 MB)")
    name = name.replace("\\", "/").split("/")[-1][:120] or "image"
    if not name.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")):
        raise ValueError("Unsupported image type. Use PNG, JPG, GIF or WEBP.")

    max_side = int(cfg.get("vision", {}).get("max_side", MAX_SIDE))
    data = _resize(data, max_side)
    img_id = uuid.uuid4().hex[:12]
    udir = uploads_dir(cfg)
    udir.mkdir(parents=True, exist_ok=True)
    fname = f"{img_id}.jpg"
    (udir / fname).write_bytes(data)

    vision_model = vision_model_name(cfg)
    description = None
    warning = None
    try:
        description = await describe_bytes(provider, vision_model, data)
    except Exception as e:
        warning = (f"Vision model '{vision_model}' could not describe this image: "
                   f"{type(e).__name__}: {e}. Install it with: "
                   f"ollama pull {vision_model}")

    db.add_image(img_id, name, len(data), fname, description, owner=owner)
    return {"id": img_id, "name": name, "size": len(data),
            "description": description, "warning": warning}


async def query_image(db, provider, vision_model: str, udir: Path, image_id: str,
                      question: str, owner: str = "") -> str:
    """Ask a follow-up question about a stored image."""
    img = db.get_image(image_id, owner=owner)
    if img is None:
        return f"ToolError: no image with id '{image_id}'. "
    p = udir / img["path"]
    if not p.exists():
        return f"ToolError: image file for '{image_id}' is missing."
    data = p.read_bytes()
    prompt = (f"Answer this question about the image. Be specific and concise.\n"
              f"Question: {question}")
    return await describe_bytes(provider, vision_model, data, prompt)
