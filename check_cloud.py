"""Astra Agent — Cloud brain check (Groq).

Tests your free GPT-4-class cloud brain DIRECTLY:
  - is the key set?
  - which models does your key actually have access to? (auto-discovery)
  - how fast is a real answer? (measured)

If the configured model is missing, it AUTO-HEALS: picks the best model your
key can use and writes it into config.json for you.

Run:  python scripts/check_cloud.py   (or double-click check_cloud.bat)
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

import httpx  # noqa: E402

GROQ_URL = os.environ.get("ASTRA_GROQ_URL", "https://api.groq.com/openai/v1")

# Preference order for auto-picking the best model your key can use.
PREFERRED = [
    "llama-3.3-70b-versatile",
    "moonshotai/kimi-k2-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "openai/gpt-oss-120b",
    "qwen/qwen3-32b",
    "groq/compound",
    "llama-3.1-8b-instant",
]


def _load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text())
        except Exception:
            pass
    return {}


def _save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


def _api_get(path: str, key: str) -> httpx.Response:
    return httpx.get(f"{GROQ_URL}{path}",
                     headers={"Authorization": f"Bearer {key}"}, timeout=30)


def _api_post(key: str, model: str) -> tuple[httpx.Response, float]:
    t0 = time.time()
    r = httpx.post(
        f"{GROQ_URL}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model,
              "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
              "max_tokens": 10},
        timeout=60)
    return r, time.time() - t0


def discover_models(key: str) -> list[str]:
    """List the models this key can actually use."""
    try:
        r = _api_get("/models", key)
        if r.status_code == 200:
            data = r.json().get("data") or []
            return [m.get("id") for m in data if m.get("id")]
    except Exception:
        pass
    return []


def pick_best(models: list[str]) -> str | None:
    for preferred in PREFERRED:
        if preferred in models:
            return preferred
    # fallback: first model that exists
    return models[0] if models else None


def main() -> int:
    print("=" * 58)
    print("  Astra Agent - Cloud brain check (Groq)")
    print("=" * 58)

    key = os.environ.get("ASTRA_GROQ_API_KEY", "").strip()
    if not key:
        print("\n[X] No Groq key found on this computer yet.")
        print("    Fix (2 minutes):")
        print("      1. console.groq.com → sign up free → API Keys → create")
        print("      2. double-click setup_groq.bat and paste the key")
        print("      3. RESTART the Astra window (start.bat)")
        return 1

    print(f"\n[OK] Key found (starts with {key[:6]}...)")

    # ---- 0. what's configured right now ----
    cfg = _load_config()
    configured = ((cfg.get("cloud") or {}).get("chat_model")
                  or PREFERRED[0])

    # ---- 1. discover which models this key can use ----
    print("[..] Checking which models your key can use...")
    models = discover_models(key)
    if models:
        print(f"[OK] Your key has access to {len(models)} model(s):")
        for m in models[:12]:
            print(f"     - {m}")
    else:
        print("[i] Couldn't list models (some accounts block the /models call)")
        print("    - that's fine, we'll just test the model directly.")

    # ---- 2. try the configured model ----
    model = configured
    r, elapsed = _api_post(key, model)

    if r.status_code == 404 or (r.status_code == 400 and "model_not_found" in r.text):
        print(f"\n[!] The configured model '{model}' isn't available on your key.")
        print("[..] Auto-healing: picking the best model your key CAN use...")
        best = pick_best(models) if models else None
        if not best:
            # /models was blocked — walk the preference list
            for candidate in PREFERRED:
                rr, _ = _api_post(key, candidate)
                if rr.status_code == 200:
                    best = candidate
                    break
        if not best:
            print("\n[X] None of the known models work with this key.")
            print("    Log in to console.groq.com → Models and check which")
            print("    models are enabled for your account, then set that name")
            print("    in config.json → cloud → chat_model.")
            return 1
        print(f"[OK] Using '{best}' instead.")
        cfg.setdefault("cloud", {})["chat_model"] = best
        _save_config(cfg)
        model = best
        r, elapsed = _api_post(key, model)

    if r.status_code == 200:
        reply = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content", "")
        print(f"\n[OK] Groq answered in {elapsed:.1f} seconds:")
        print(f"     \"{reply.strip()}\"")
        # success → make sure the CPU fast lane is ON so every question
        # uses the cloud brain automatically
        cfg.setdefault("cloud", {})["auto_use_all"] = True
        cfg.setdefault("cloud", {})["enabled"] = True
        _save_config(cfg)
        print("[OK] Fast lane ON - every question will use the cloud brain.")
        print(f"\n✓ Your cloud brain WORKS with model '{model}'.")
        print("  Restart Astra (close the black window, run start.bat again)")
        print("  and every question will use this fast cloud brain.")
        return 0

    if r.status_code in (401, 403):
        print(f"\n[X] Groq rejected the key (HTTP {r.status_code}):")
        print(f"    {str(r.json().get('error', {}).get('message', r.json()))[:150]}")
        print("    → Create a NEW key at console.groq.com and run setup_groq.bat again.")
        return 1

    print(f"\n[X] Groq answered with HTTP {r.status_code}:")
    print(f"    {str(r.json())[:200]}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
