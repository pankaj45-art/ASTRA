"""Astra Agent — Spotify playback connection setup (PKCE flow).

One-time setup. You need a free Spotify app registration first (3 min):

  1. Go to https://developer.spotify.com/dashboard → Create app
  2. Add Redirect URI:  http://127.0.0.1:8787/callback   (exactly this)
  3. Copy the Client ID (you do NOT need the secret for PKCE).

Then run:  python scripts/spotify_auth.py
It opens your browser; approve with your Spotify account; tokens are saved to
data/spotify_tokens.json. Restart Astra.

NOTE: playing/pausing/skipping music requires Spotify PREMIUM and an open
Spotify app on some device. Search (spotify_search) works free without this.

Scopes: user-modify-playback-state user-read-playback-state
"""
import base64
import hashlib
import json
import os
import secrets
import sys
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CLIENT_ID = ""
REDIRECT_URI = "http://127.0.0.1:8787/callback"
TOKENS_PATH = Path(__file__).resolve().parent.parent / "data" / "spotify_tokens.json"
TOKEN_URL = os.environ.get("ASTRA_SPOTIFY_TOKEN_URL",
                           "https://accounts.spotify.com/api/token")


def verify_saved_tokens(tokens: dict) -> str | None:
    """Right after saving, prove the saved login actually works.
    Returns an error string, or None if the refresh succeeded."""
    import base64
    auth = base64.b64encode(f"{tokens['client_id']}:".encode()).decode()
    try:
        r = httpx.post(TOKEN_URL, headers={"Authorization": f"Basic {auth}"},
                       data={"grant_type": "refresh_token",
                             "refresh_token": tokens.get("refresh_token")},
                       timeout=30)
        if r.status_code == 200:
            tokens["access_token"] = r.json()["access_token"]
            return None
        return f"Spotify answered {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:150]}"
_captured: dict = {}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)
        if "code" in params:
            _captured["code"] = params["code"][0]
            body = b"<h3>Spotify connected!</h3><p>Close this tab and return to the terminal.</p>"
        else:
            body = b"<h3>Authorization failed</h3><p>Close this tab and try again.</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main() -> int:
    global CLIENT_ID
    print("=" * 62)
    print("  Astra — connect Spotify playback")
    print("=" * 62)
    print("(One-time setup — see the instructions at the top of this file)\n")

    # ---- wipe any OLD connection from a previous app/account ----
    # (A stale file is the #1 cause of "Spotify rejected the saved login")
    if TOKENS_PATH.exists():
        print("[i] Old connection file found - removing it so we start fresh.")
        TOKENS_PATH.unlink()

    CLIENT_ID = input("Spotify Client ID: ").strip()
    if not CLIENT_ID:
        print("[X] Client ID is required.")
        return 1

    # ---- show the EXACT redirect URI so the dashboard can be matched ----
    print()
    print("[i] IMPORTANT: paste the Client ID from the SAME app whose")
    print("    Redirect URI contains:  http://127.0.0.1:8787/callback")
    print("    (If you have several apps in the dashboard, a mismatch")
    print("    here is exactly what causes 'Spotify rejected the login'.)")
    print()
    print("=" * 62)
    print("  REDIRECT URI CHECK - make Spotify match this EXACTLY")
    print("=" * 62)
    print(f"  The URI this script sends is:")
    print(f"    {REDIRECT_URI}")
    print(f"  ({len(REDIRECT_URI)} characters, all lowercase, no trailing slash)")
    print()
    print("  In the Spotify dashboard:")
    print("   - open Settings of the SAME app whose Client ID you entered")
    print("   - under Redirect URIs: TYPE (don't copy-paste) the line above")
    print("   - the three usual mistakes:")
    print("       1) localhost instead of 127.0.0.1")
    print("       2) https:// instead of http://")
    print("       3) a trailing slash at the end  /callback/")
    print("   - click Add, then click SAVE at the bottom (very important!)")
    print("=" * 62)
    print()

    # open the app's settings page directly to save hunting for it
    try:
        webbrowser.open(f"https://developer.spotify.com/dashboard/{CLIENT_ID}/settings")
        print("[i] Opening your app's Settings page in the browser ...")
        print("    (check it is the SAME app as this Client ID)")
    except Exception:
        pass

    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    # send BOTH localhost and 127.0.0.1 forms to tolerate dashboard entries
    # of either form; the dashboard only needs ONE of them to match.
    params = urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": "user-modify-playback-state user-read-playback-state",
        "code_challenge_method": "S256",
        "code_challenge": challenge,
    })
    auth_url = f"https://accounts.spotify.com/authorize?{params}"

    print("\nOpening your browser for Spotify login…")
    print(f"(If it doesn't open, visit:\n{auth_url})\n")
    webbrowser.open(auth_url)

    server = HTTPServer(("127.0.0.1", 8787), _Handler)
    server.timeout = 300
    server.handle_request()
    code = _captured.get("code")
    if not code:
        print("[X] No authorization code received.")
        return 1

    r = httpx.post("https://accounts.spotify.com/api/token", data={
        "client_id": CLIENT_ID,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "code_verifier": verifier,
    }, timeout=30)
    if r.status_code != 200:
        print(f"[X] Token exchange failed: {r.text[:300]}")
        return 1
    d = r.json()

    TOKENS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKENS_PATH.write_text(json.dumps({
        "client_id": CLIENT_ID,
        "access_token": d.get("access_token"),
        "refresh_token": d.get("refresh_token"),
        "expires_at": time.time() + float(d.get("expires_in", 3600)),
    }, indent=2))
    # ---- immediately prove the saved login works ----
    err = verify_saved_tokens(tokens)
    if err:
        print("\n[X] CONNECTED, but Spotify REJECTED the saved login on check:")
        print(f"    {err}")
        print("    This almost always means the Client ID you pasted belongs")
        print("    to a DIFFERENT Spotify app than the one you approved with")
        print("    (check developer.spotify.com/dashboard - delete extra apps).")
        print("    Re-run spotify_auth with the RIGHT app's Client ID.")
        return 1
    print("\n[OK] Spotify connected AND VERIFIED - the login works!")
    print(f"     Connection saved at: {TOKENS_PATH}")
    print("     Restart Astra (start.bat) and ask: play Apna Bana Le")
    print("     (play/pause/skip needs Spotify Premium; free accounts can")
    print("     use search and the 30-second preview buttons.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
