"""Astra Agent — share on the internet with a FREE public URL.

Run:  share.bat   (or: python scripts/share.py)

Creates a public https URL like  https://astra-xxxx.trycloudflare.com
using Cloudflare's free Quick Tunnel:
  - no account, no credit card, no router/port-forwarding
  - works from behind any internet connection (even CGNAT)
  - the URL works while BOTH windows stay open (Astra + this one)
  - the URL changes each time you restart the tunnel

For a PERMANENT URL (same address every day), see WEBSITE_GUIDE.md →
"Tailscale Funnel" or "your own domain".
"""
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL_RE = re.compile(r"https://[-a-z0-9]+\.trycloudflare\.com")
DOWNLOAD_URL = ("https://github.com/cloudflare/cloudflared/releases/"
                "latest/download/cloudflared-windows-amd64.exe")


def astra_running(port: int) -> bool:
    try:
        import httpx
        httpx.get(f"http://localhost:{port}/api/health", timeout=3).raise_for_status()
        return True
    except Exception:
        return False


def find_cloudflared() -> str | None:
    # 1. on PATH (e.g. installed via winget)
    p = shutil.which("cloudflared")
    if p:
        return p
    # 2. winget's Links folder (winget installs land there)
    if os.name == "nt":
        links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe"
        if links.exists():
            return str(links)
    # 3. downloaded next to Astra
    local = ROOT / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    if local.exists():
        return str(local)
    return None


def download_cloudflared() -> str | None:
    dest = ROOT / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    print(f"[..] Downloading cloudflared (free tunnel tool, ~50 MB) ...")
    try:
        req = urllib.request.Request(DOWNLOAD_URL, headers={"User-Agent": "AstraAgent/1.0"})
        with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as f:
            total = 0
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                total += len(chunk)
                if total % (5 * 1024 * 1024) < len(chunk):
                    print(f"    downloaded {total // (1024 * 1024)} MB ...")
        if os.name != "nt":
            os.chmod(dest, 0o755)
        print("[OK] cloudflared downloaded.")
        return str(dest)
    except Exception as e:
        print(f"[X] Download failed ({type(e).__name__}: {str(e)[:120]}).")
        print("    Alternative: open PowerShell and run:")
        print('      winget install Cloudflare.cloudflared')
        print("    then run share.bat again.")
        return None


def main() -> int:
    print("=" * 62)
    print("  Astra Agent - share on the internet (free public URL)")
    print("=" * 62)
    port = int(os.environ.get("ASTRA_PORT", "8000"))

    # ---- 1. Astra must be running ----
    if not astra_running(port):
        print()
        print("[X] Astra isn't running yet.")
        print("    1. Keep the Astra black window open (start.bat).")
        print("    2. Run share.bat again.")
        try:
            input("Press Enter to exit.")
        except (EOFError, KeyboardInterrupt):
            pass
        return 1
    print(f"[OK] Astra is running on port {port}.")

    # ---- 2. cloudflared present? ----
    cf = find_cloudflared()
    if cf is None:
        cf = download_cloudflared()
    if cf is None:
        try:
            input("Press Enter to exit.")
        except (EOFError, KeyboardInterrupt):
            pass
        return 1
    print(f"[OK] Tunnel tool ready ({cf}).")

    # ---- 3. start the tunnel and watch for the URL ----
    print()
    print("[..] Creating your public URL ... (first time takes ~5 seconds)")
    print("     Keep THIS window open - closing it ends the public URL.")
    print()
    proc = subprocess.Popen(
        [cf, "tunnel", "--url", f"http://localhost:{port}", "--no-autoupdate"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, encoding="utf-8", errors="replace")
    url = None
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            print(line)
            m = URL_RE.search(line)
            if m and url is None:
                url = m.group(0)
                print()
                print("*" * 62)
                print("  YOUR PUBLIC URL - share this with anyone:")
                print()
                print(f"      {url}")
                print()
                print("  - Works on phones, tablets and computers, anywhere")
                print("  - Works while THIS window and the Astra window stay open")
                print("  - New URL each time you run share.bat")
                print("    (permanent URL: see WEBSITE_GUIDE.md - Tailscale Funnel)")
                print("*" * 62)
                print()
                try:
                    webbrowser.open(url)
                except Exception:
                    pass
                # ---- SELF-CHECK: is the URL actually LIVE? ----
                print("[..] Verifying the URL is live ...")
                live = False
                try:
                    import httpx
                    for attempt in range(10):  # tunnel takes a few seconds
                        try:
                            r = httpx.get(url, timeout=15, follow_redirects=True)
                            if r.status_code < 500:
                                live = True
                                break
                        except Exception:
                            time.sleep(2)
                except Exception:
                    pass
                if live:
                    print()
                    print("[OK] URL IS LIVE - visitors can open it right now.")
                    print("     KEEP BOTH WINDOWS OPEN (Astra + this one).")
                    print("     Do NOT let the PC sleep (Power settings -> Never).")
                else:
                    print()
                    print("[!] WARNING: the URL did not answer yet. Common fixes:")
                    print("    1. Keep the Astra window open too (start.bat).")
                    print("    2. Windows Firewall may be blocking cloudflared:")
                    print("       Windows Security -> Firewall -> Allow an app ->")
                    print("       find 'cloudflared' -> tick Private AND Public.")
                    print("    3. Some antivirus programs silently block cloudflared -")
                    print("       check its quarantine/blocked list.")
                    print("    4. Then close this window and run share.bat again.")
                print()

                # ---- WATCHDOG: re-check every 30s and warn if it dies ----
                if live:
                    def _still_live() -> bool:
                        try:
                            import httpx
                            r = httpx.get(url, timeout=15, follow_redirects=True)
                            return r.status_code < 500
                        except Exception:
                            return False

                    down_count = 0
                    while True:
                        time.sleep(30)
                        if not _still_live():
                            down_count += 1
                            if down_count == 1:
                                print()
                                print("[!] WARNING: the URL just went DOWN!")
                                print("    Most common reason: a black window was closed")
                                print("    or the PC went to sleep.")
                                print("    Fix: keep both windows open, power -> Never")
                                print("    sleep, then run share.bat again (new URL).")
                            else:
                                print(f"[!] still down ({down_count}) ...")
                        elif down_count:
                            down_count = 0
                            print("[OK] URL is back up.")
    except KeyboardInterrupt:
        print("\nClosing the tunnel ...")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
