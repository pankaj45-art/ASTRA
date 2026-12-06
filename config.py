"""Astra Agent — configuration loader."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "5.23.1"  # bump whenever a user-facing fix ships
CONFIG_PATH = ROOT / "config.json"
ENV = os.environ


def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    # TURBO mode (turbo.bat): most questions go to the tiny fast brain
    if ENV.get("ASTRA_TURBO", "0") == "1":
        cfg.setdefault("routing", {})["fast_max_chars"] = 400
        for key in ("fast", "smart"):
            m = cfg.get("models", {}).get(key)
            if m and m.get("max_tokens", 0) > 500:
                m["max_tokens"] = 500
    return cfg


def resolve_path(cfg: dict, key: str) -> Path:
    """Config paths are relative to the project root."""
    p = Path(cfg.get(key, ""))
    return p if p.is_absolute() else ROOT / p


def is_mock() -> bool:
    """Demo mode: runs without Ollama so you can preview the UI anywhere."""
    return ENV.get("ASTRA_MOCK", "0") == "1"


def get_ollama_url(cfg: dict) -> str:
    return ENV.get("OLLAMA_URL", cfg.get("ollama_url", "http://localhost:11434"))


def enabled_model_keys(cfg: dict) -> list[str]:
    """Model keys that are enabled and not embeddings."""
    out = []
    for key, spec in cfg.get("models", {}).items():
        if spec.get("enabled", True) and key != "embed":
            out.append(key)
    return out


def workspace_for(cfg: dict, owner: str = "") -> Path:
    """Per-user workspace folder. A single shared folder is used when no
    owner is set (e.g. legacy/demo usage)."""
    base = resolve_path(cfg, "workspace_dir")
    if owner:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in owner)
        return base / safe
    return base


def model_name(cfg: dict, key: str) -> str:
    return cfg["models"][key]["name"]


def embed_model_name(cfg: dict) -> str | None:
    spec = cfg.get("models", {}).get("embed")
    if spec and spec.get("enabled", True):
        return spec["name"]
    return None


def cloud_enabled(cfg: dict) -> bool:
    """True when the cloud (GPT-4-class) backend is configured AND has a key."""
    cloud = cfg.get("cloud") or {}
    if not cloud.get("enabled"):
        return False
    return bool(ENV.get(cloud.get("api_key_env", ""), "").strip())


def cloud_model_name(cfg: dict) -> str:
    return (cfg.get("cloud") or {}).get("chat_model", "gpt-4o-mini")


def cloud_auto_all(cfg: dict) -> bool:
    """CPU-only fast lane: route EVERYTHING except tiny small talk to the
    cloud brain (local CPU inference is 10-20x slower)."""
    return bool((cfg.get("cloud") or {}).get("auto_use_all", False))
