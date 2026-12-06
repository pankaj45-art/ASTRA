"""Astra Agent — Google (Gmail + Calendar) connection setup.

One-time setup. You need free Google Cloud credentials first (5 min):

  1. Go to https://console.cloud.google.com → create a project
  2. APIs & Services → Library → enable "Gmail API" and "Google Calendar API"
  3. APIs & Services → OAuth consent screen:
       - User type: External, add your own email as a test user
       - Scopes: gmail.readonly, gmail.send, calendar.events (see below)
  4. APIs & Services → Credentials → Create credentials → OAuth client ID
       - Application type: "Desktop app"
       - Add redirect URI:  http://localhost:8080/   (exactly this)
  5. Download the JSON or copy the Client ID and Client Secret.

Then run:  python scripts/google_auth.py
It opens your browser; approve with your Google account; tokens are saved to
data/google_tokens.json. Restart Astra — Gmail & Calendar tools come alive.

Scopes used:
  https://www.googleapis.com/auth/gmail.readonly
  https://www.googleapis.com/auth/gmail.send
  https://www.googleapis.com/auth/calendar.events
"""
import json
import os
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

REDIRECT_URI = "http://localhost:8080/"
TOKENS_PATH = Path(__file__).resolve().parent.parent / "data" / "google_tokens.json"
SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly "
    "https://www.googleapis.com/auth/gmail.send "
    "https://www.googleapis.com/auth/calendar.events"
)

_captured: dict = {}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)
        if "code" in params:
            _captured["code"] = params["code"][0]
            body = b"<h3>Google connected!</h3><p>You can close this tab and return to the terminal.</p>"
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
    print("=" * 62)
    print("  Astra — connect Gmail + Google Calendar")
    print("=" * 62)
    print("(One-time setup — see the instructions at the top of this file)\n")

    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip() or \
        input("Google Client ID: ").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip() or \
        input("Google Client Secret: ").strip()
    if not client_id or not client_secret:
        print("[X] Both Client ID and Secret are required.")
        return 1

    params = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
    })
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    print("\nOpening your browser for Google login…")
    print(f"(If it doesn't open, visit:\n{auth_url})\n")
    webbrowser.open(auth_url)

    server = HTTPServer(("127.0.0.1", 8080), _Handler)
    server.timeout = 300
    server.handle_request()  # waits for the redirect
    code = _captured.get("code")
    if not code:
        print("[X] No authorization code received.")
        return 1

    # exchange the code
    r = httpx.post("https://oauth2.googleapis.com/token", data={
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }, timeout=30)
    if r.status_code != 200:
        print(f"[X] Token exchange failed: {r.text[:300]}")
        return 1
    d = r.json()

    import time
    TOKENS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKENS_PATH.write_text(json.dumps({
        "client_id": client_id,
        "client_secret": client_secret,
        "access_token": d.get("access_token"),
        "refresh_token": d.get("refresh_token"),
        "expires_at": time.time() + float(d.get("expires_in", 3600)),
    }, indent=2))
    print("\n[OK] Google connected! Tokens saved to data/google_tokens.json")
    print("     Restart Astra — you can now use gmail_search, gmail_read,")
    print("     gmail_send, calendar_today and calendar_create.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
