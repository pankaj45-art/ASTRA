"""Astra Agent launcher — reliable startup for Windows (Python, not batch)."""
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

VERSION = "5.23.1"


def main() -> int:
    print(f"Starting Astra Agent v{VERSION} - cloud-fix build...")
    print("Keep this window open while using Astra. Close it to shut down.")
    print()

    # ---- 1. self-check: are these the NEW files? ----
    provider = ROOT / "app" / "provider.py"
    provider_src = provider.read_text(errors="ignore") if provider.exists() else ""
    if (not provider_src or "_normalize_messages" not in provider_src
            or "GROQ-ID-FIX" not in provider_src or "GROQ-TOOL-ID-FIX" not in provider_src):
        print("[OLD VERSION] This folder contains OLD Astra files.")
        print("  To fix:")
        print("  1. Close this window.")
        print("  2. Delete this whole astra folder - right-click, Delete.")
        print("  3. Download the NEW astra-agent.zip from the chat.")
        print("  4. Right-click it, Extract All, Extract.")
        print("  5. Run start.bat from the NEW folder.")
        input("Press Enter to exit.")
        return 1
    print("[OK] Files are the new build.")

    # ---- 2. stop any OLD Astra server still running on port 8000 ----
    if os.name == "nt":
        try:
            out = subprocess.run(["netstat", "-ano"], capture_output=True,
                                 text=True, timeout=20).stdout
            killed = False
            for line in out.splitlines():
                if ":8000" in line and "LISTENING" in line:
                    pid = line.split()[-1]
                    print("[i] Old Astra server found - stopping it.")
                    subprocess.run(["taskkill", "/PID", pid, "/F"],
                                   capture_output=True, timeout=20)
                    killed = True
            if killed:
                print("[OK] Old server stopped.")
        except Exception:
            pass

    # ---- 3. python present ----
    try:
        subprocess.run([sys.executable, "--version"], capture_output=True, timeout=10)
    except Exception:
        print("[X] Python not found. Install it from python.org and tick")
        print("    'Add python.exe to PATH', then run this again.")
        input("Press Enter to exit.")
        return 1

    # ---- 4. GPU or CPU? ----
    gpu = None
    try:
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=memory.total",
                              "--format=csv,noheader"], capture_output=True,
                             text=True, timeout=20)
    except Exception:
        pass
    if gpu and gpu.returncode == 0 and gpu.stdout.strip():
        print("GPU detected with " + gpu.stdout.strip().splitlines()[0]
              + " - models load on demand.")
        print("The first question may take a few extra seconds, then answers stay fast.")
    else:
        print("CPU MODE - no NVIDIA GPU found.")
        print("Local models would be too slow, so Astra uses the free cloud brain.")
        print("If you have not connected it yet, run setup_groq.bat one time.")
    print()

    # ---- 5. open the browser ----
    try:
        webbrowser.open("http://localhost:8000")
    except Exception:
        pass

    # ---- 6. start the server ----
    port = int(os.environ.get("ASTRA_PORT", "8000"))
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
