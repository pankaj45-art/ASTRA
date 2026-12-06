"""Astra Agent — Spotify Doctor (definitive).

Run:  check_spotify.bat   (or: python scripts/check_spotify.py)

Checks everything that can block playback and prints ONE verdict with the
exact fix:
  1. connection file present in THIS folder?
  2. is the saved Spotify login still valid? (auto-refreshes it)
  3. Premium or free?  (play/pause/skip needs Premium — Spotify's rule)
  4. is a Spotify device open somewhere? (phone/PC)
  5. TEST: can Astra actually send a pause command right now?
     (if Premium + device: this proves the whole chain works)
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOKENS_PATH = ROOT / "data" / "spotify_tokens.json"
API = os.environ.get("ASTRA_SPOTIFY_API_BASE", "https://api.spotify.com")
TOKEN_URL = os.environ.get("ASTRA_SPOTIFY_TOKEN_URL",
                           "https://accounts.spotify.com/api/token")


def _token(tokens: dict) -> str | None:
    import base64
    auth = base64.b64encode(f"{tokens['client_id']}:".encode()).decode()
    r = httpx.post(TOKEN_URL, headers={"Authorization": f"Basic {auth}"},
                   data={"grant_type": "refresh_token",
                         "refresh_token": tokens.get("refresh_token")},
                   timeout=30)
    if r.status_code != 200:
        return None
    access = r.json()["access_token"]
    tokens["access_token"] = access
    TOKENS_PATH.write_text(json.dumps(tokens, indent=2))
    return access


def main() -> int:
    print("=" * 58)
    print("  Astra Agent - Spotify Doctor")
    print("=" * 58)

    # ---- 1. file ----
    print(f"\n[1] Connection file: {TOKENS_PATH}")
    if not TOKENS_PATH.exists():
        print("    ✗ NOT FOUND.")
        print("\n    ONE-TIME FIX (2 minutes, run in THIS black window):")
        print("      1. Type:   python scripts\\spotify_auth.py")
        print("      2. Paste your Spotify app Client ID (from")
        print("         developer.spotify.com/dashboard -> your app -> Settings)")
        print("      3. Approve in the browser - wait for [OK] Spotify connected!")
        print("      4. Run check_spotify again.")
        print("\n    (Playback also needs Spotify PREMIUM - free accounts can")
        print("    only use search + 30-second previews.)")
        return 1
    print("    ✓ found.")
    try:
        tokens = json.loads(TOKENS_PATH.read_text())
    except Exception:
        print("    ✗ unreadable. Delete data\\spotify_tokens.json and re-run")
        print("      spotify_auth.py.")
        return 1

    # ---- 2. login valid ----
    print("\n[2] Spotify login ...")
    access = _token(tokens)
    if access is None:
        print("    ✗ Spotify rejected the saved login.")
        print("      USUAL CAUSE: the saved connection belongs to a DIFFERENT")
        print("      Spotify app than the Client ID you last used (e.g. you")
        print("      created a second app).")
        print("    FIX (2 minutes, same window):")
        print("      1. Type:   spotify_auth   (it auto-removes the old file)")
        print("      2. Paste the Client ID from THE SAME app that has the")
        print("         Redirect URI  http://127.0.0.1:8787/callback  in its")
        print("         Settings. Then approve in the browser.")
        print("      3. Type:   check_spotify   again.")
        return 1
    print("    ✓ login valid (token refreshed).")

    # ---- 3. premium? ----
    print("\n[3] Account type ...")
    me = httpx.get(f"{API}/v1/me",
                   headers={"Authorization": f"Bearer {access}"}, timeout=30)
    if me.status_code != 200:
        print("    ✗ account read failed - re-run spotify_auth.py and")
        print("      approve ALL permission checkboxes.")
        return 1
    product = me.json().get("product", "unknown")
    print(f"    {'✓' if product == 'premium' else '✗'} {product} account.")
    premium = product == "premium"
    if not premium:
        print("      Spotify blocks play/pause/skip on FREE accounts.")
        print("      Works free instead: search songs + 30-second preview")
        print("      buttons in chat. Or upgrade: spotify.com/premium")

    # ---- 4. devices ----
    print("\n[4] Playback devices ...")
    dev = httpx.get(f"{API}/v1/me/player/devices",
                    headers={"Authorization": f"Bearer {access}"}, timeout=30)
    devices = []
    if dev.status_code == 200:
        devices = (dev.json().get("devices") or [])
    if not devices:
        print("    ✗ none open.")
        print("      FIX: open the Spotify app on phone/PC, play one song,")
        print("      keep the app OPEN, then ask Astra again.")
    else:
        for d in devices[:3]:
            print(f"    ✓ {d.get('name')} ({d.get('type')})"
                  + (" - active" if d.get("is_active") else ""))

    # ---- 5. live test: send a real pause command ----
    print("\n[5] Live test: sending a real pause command ...")
    if premium and devices:
        r = httpx.put(f"{API}/v1/me/player/pause",
                      headers={"Authorization": f"Bearer {access}"}, timeout=30)
        if r.status_code in (200, 204):
            print("    ✓ PAUSE COMMAND ACCEPTED - the whole chain works!")
            print("      (your music just paused - press play again)")
            print("\n      RESULT: everything is connected. In Astra say:")
            print("      'play Apna Bana Le' - then 'resume' if needed.")
        else:
            print(f"    ✗ pause returned HTTP {r.status_code}: {r.text[:150]}")
            print("      Tell this to the Astra chat - this is the real reason.")
    elif premium:
        print("    skipped (no device open - see [4]).")
    else:
        print("    skipped (free account - see [3]).")

    # ---- verdict ----
    print("\n" + "=" * 58)
    print("  VERDICT")
    print("=" * 58)
    if not premium:
        print("  Playback is BLOCKED BY SPOTIFY on your free account.")
        print("  This can never be 'fixed' by Astra - it's Spotify's rule.")
        print("  FREE today: search + ▶ 30-second previews in chat.")
        print("  FULL control: Spotify Premium (~Rs 119/month).")
    elif not devices:
        print("  Connected + Premium - just open Spotify on a device first.")
    else:
        print("  ALL GREEN - restart Astra and say: play Apna Bana Le")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
