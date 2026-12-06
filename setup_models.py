"""Astra Agent — downloads the local models via Ollama and reports storage used.

Run:  python scripts/setup_models.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config as cfg_mod  # noqa: E402

BUDGET_GB = 20.0


def run(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def main() -> int:
    if shutil.which("ollama") is None:
        print("\n[X] 'ollama' command not found.")
        print("    Install Ollama first:  https://ollama.com/download  (Windows/Mac/Linux)")
        print("    Then open the Ollama app once, and re-run this script.")
        return 1

    cfg = cfg_mod.load_config()
    models = []
    for key in cfg_mod.enabled_model_keys(cfg):
        models.append((key, cfg_mod.model_name(cfg, key)))
    embed = cfg_mod.embed_model_name(cfg)
    if embed:
        models.append(("embed", embed))
    if cfg.get("vision", {}).get("enabled", True):
        models.append(("vision", cfg.get("vision", {}).get("model", "moondream")))

    print("=" * 62)
    print("  Astra Agent — model setup")
    print("=" * 62)
    for key, name in models:
        print(f"\nDownloading {name}  ({key}) …")
        p = subprocess.run(["ollama", "pull", name])
        if p.returncode != 0:
            print(f"  [!] Failed to pull {name}. You can retry later with:  ollama pull {name}")

    # Report sizes
    out = run(["ollama", "list"])
    print("\n" + "=" * 62)
    print("  Installed models:")
    print("=" * 62)
    print(out.strip() or "  (none)")

    try:
        from ddgs import DDGS  # noqa: F401
        ddg_ok = True
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # noqa: F401
            ddg_ok = True
        except ImportError:
            ddg_ok = False
    print(f"  Web search (DuckDuckGo, free): {'OK' if ddg_ok else 'MISSING — pip install -r requirements.txt'}")

    # Storage estimate
    total_gb = 0.0
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            size = float(parts[1])
            unit = parts[2].upper()
        except ValueError:
            continue
        if unit.startswith("G"):
            gb = size
        elif unit.startswith("M"):
            gb = size / 1024
        elif unit.startswith("K"):
            gb = size / 1024 / 1024
        elif unit.startswith("B"):
            gb = size / 1024 / 1024 / 1024
        else:
            gb = 0.0
        total_gb += gb
    print("\n" + "-" * 62)
    print(f"  Models use ~{total_gb:.1f} GB of disk (incl. Python + Ollama ≈ {total_gb + 1.0:.1f} GB)")
    print(f"  Your budget:  {BUDGET_GB:.0f} GB")
    if total_gb + 1.0 <= BUDGET_GB:
        print(f"  [OK] Well within budget — {BUDGET_GB - total_gb - 1.0:.1f} GB free for files & future models.")
    else:
        print("  [!] Over budget — disable the coder model in config.json and re-run.")

    # ---- Voice warm-up (so first voice chat is instant) ----
    vcfg = cfg.get("voice", {})
    print("\n[..] Pre-downloading voice models (speech-to-text ~145 MB + voice ~60 MB)…")
    stt_model = vcfg.get("stt_model", "base.en")
    try:
        from faster_whisper import WhisperModel
        WhisperModel(stt_model, device="cpu", compute_type="int8")
        print(f"  [OK] Speech-to-text model '{stt_model}' ready")
    except Exception as e:
        print(f"  [!] Speech-to-text download failed ({e}) — it will retry on first use")
    try:
        pv = vcfg.get("piper_voice", "en_US-lessac-medium")
        try:
            from piper.download_voices import download_voice
            from piper import PiperVoice
            vdir = Path(cfg.get("voice_cache_dir", "data/tts_cache")) / "piper_voices"
            vdir.mkdir(parents=True, exist_ok=True)
            onnx = vdir / f"{pv}.onnx"
            if not onnx.exists():
                download_voice(pv, vdir)
            PiperVoice.load(onnx)
        except ImportError:
            from piper import PiperVoice, download_voices, get_voice_path
            download_voices(pv)
            PiperVoice.load(get_voice_path(pv))
        print(f"  [OK] Text-to-speech voice '{pv}' ready")
    except Exception as e:
        print(f"  [!] Voice download failed ({e}) — Astra will use a fallback voice")

    print("\nDone! Start the agent with:  start.bat   (Windows)  or  ./start.sh  (Mac/Linux)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
