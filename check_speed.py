"""Astra Agent — Speed Doctor.

Diagnoses WHY Astra is slow on THIS machine and prints a verdict with fixes.
Run:  python scripts/check_speed.py   (or double-click check_speed.bat)

Checks:
  1. GPU presence + how much VRAM
  2. whether Ollama is actually using the GPU
  3. real measured speed (tokens/sec) of both brains
Then prints the verdict + the exact fix.
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
FAST_MODEL = "llama3.2:3b-instruct-q4_K_M"
SMART_MODEL = "llama3.1:8b-instruct-q4_K_M"


def _run(cmd: list[str]) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return r.returncode, (r.stdout or "").strip()
    except Exception as e:
        return -1, str(e)


def check_gpu() -> dict:
    if shutil.which("nvidia-smi") is None:
        return {"present": False, "detail": "nvidia-smi not found"}
    code, out = _run(["nvidia-smi", "--query-gpu=name,memory.total",
                      "--format=csv,noheader"])
    if code != 0:
        return {"present": False, "detail": out or "nvidia-smi failed"}
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines:
        return {"present": False, "detail": "no GPU rows"}
    name, mem = (lines[0].split(",") + ["unknown"])[:2]
    try:
        mib = int(mem.strip().replace("MiB", "").strip())
    except ValueError:
        mib = 0
    return {"present": True, "name": name.strip(),
            "vram_gb": round(mib / 1024, 1)}


def check_ollama_processor() -> str:
    """Which processor does Ollama currently use for loaded models?"""
    if shutil.which("ollama") is None:
        return "ollama command not found"
    code, out = _run(["ollama", "ps"])
    if code != 0:
        return f"ollama ps failed: {out[:80]}"
    return out.strip() or "(nothing loaded right now)"


def timed_generate(model: str, n_predict: int = 40) -> dict:
    """Time a real generation and return tokens/sec."""
    payload = {"model": model, "prompt": "Say hello.", "stream": False,
               "options": {"num_predict": n_predict, "temperature": 0}}
    t0 = time.time()
    try:
        r = httpx.post(f"{OLLAMA}/api/generate", json=payload, timeout=300)
        d = r.json()
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:100]}"}
    total = time.time() - t0
    eval_count = d.get("eval_count") or 0
    # Ollama reports durations in NANOSECONDS
    load_s = (d.get("load_duration") or 0) / 1e9
    eval_s = (d.get("eval_duration") or 0) / 1e9
    tps = eval_count / eval_s if eval_s > 0 else 0
    return {"ok": True, "model": model, "total_s": round(total, 1),
            "load_s": round(load_s, 1), "eval_s": round(eval_s, 2),
            "tokens": eval_count, "tokens_per_sec": round(tps, 1)}


def main() -> int:
    print("=" * 62)
    print("  Astra Agent — Speed Doctor")
    print("=" * 62)

    # ---- 1. GPU ----
    gpu = check_gpu()
    print("\n[1] Graphics card")
    if gpu["present"]:
        print(f"    ✓ {gpu['name']}  ({gpu['vram_gb']} GB VRAM)")
        gpu_verdict = ("great" if gpu["vram_gb"] >= 12 else
                       "ok" if gpu["vram_gb"] >= 6 else "small")
    else:
        print(f"    ✗ No NVIDIA GPU detected ({gpu['detail']})")
        print("      → Ollama runs on the CPU, which is 10-20x slower.")
        gpu_verdict = "none"

    # ---- 2. is ollama even there? ----
    print("\n[2] Ollama")
    if shutil.which("ollama") is None:
        print("    ✗ ollama command not found — reinstall Ollama.")
        return 1
    try:
        httpx.get(f"{OLLAMA}/api/tags", timeout=5).raise_for_status()
        print("    ✓ running")
    except Exception as e:
        print(f"    ✗ not running ({type(e).__name__}) — open the Ollama app,")
        print("      wait 30 seconds, then re-run this.")
        return 1

    # ---- 3. what's loaded, on which processor ----
    print("\n[3] What Ollama is using right now")
    print("    " + check_ollama_processor().replace("\n", "\n    "))

    # ---- 4. real measurements ----
    print("\n[4] Measuring real speed (takes a few seconds each)...")
    fast = timed_generate(FAST_MODEL)
    if fast.get("ok"):
        print(f"    fast brain : {fast['tokens_per_sec']} tokens/sec "
              f"(load {fast['load_s']}s + answer {fast['eval_s']}s)")
    else:
        print(f"    fast brain : not installed ({fast.get('error')[:60]})")
        print(f"      → run: ollama pull {FAST_MODEL}")
    smart = timed_generate(SMART_MODEL)
    if smart.get("ok"):
        print(f"    smart brain: {smart['tokens_per_sec']} tokens/sec "
              f"(load {smart['load_s']}s + answer {smart['eval_s']}s)")
    else:
        print(f"    smart brain: not installed ({smart.get('error')[:60]})")
        print(f"      → run: ollama pull {SMART_MODEL}")

    # ---- 5. verdict ----
    print("\n" + "=" * 62)
    print("  VERDICT")
    print("=" * 62)
    tps = (fast.get("tokens_per_sec") or 0, smart.get("tokens_per_sec") or 0)
    best_tps = max(tps)
    if gpu_verdict == "none":
        print("  Your PC has no NVIDIA GPU, so local models run on the CPU.")
        print("  That's why answers feel slow — no setting can fix physics.")
        print()
        print("  ★ BEST FIX (2 minutes, free):")
        print("    1. Sign up free at console.groq.com, create an API key")
        print("    2. Double-click setup_groq.bat and paste the key")
        print("    3. In Astra, pick 'Model: GPT-4 class' — answers in 1-2 sec")
    elif best_tps >= 25:
        print(f"  Your machine is FAST ({best_tps} tokens/sec).")
        print("  If Astra still feels slow, run turbo.bat for max speed,")
        print("  or use the free GPT-4-class cloud brain (setup_groq.bat).")
    elif best_tps >= 8:
        print(f"  Your machine is OK ({best_tps} tokens/sec).")
        print("  Answers take ~3-10 seconds for normal questions. For snappier")
        print("  answers run turbo.bat, or setup_groq.bat for 1-2 sec replies.")
    else:
        print(f"  Your machine is slow ({best_tps} tokens/sec).")
        print("  Possible causes:")
        print("   - Ollama isn't using the GPU (check [3] above: '100% CPU' = problem)")
        print("     → update your NVIDIA driver, restart Ollama, re-run this.")
        print("   - Not enough VRAM → the model is swapping.")
        print("  For guaranteed-fast answers: setup_groq.bat (free GPT-4-class")
        print("  cloud brain, 1-2 second replies).")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
