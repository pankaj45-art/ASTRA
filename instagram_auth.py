"""Astra Agent — Instagram connection setup (official Graph API, OAuth flow).

One-time setup. Prerequisites:
  1. An Instagram BUSINESS or CREATOR account (personal accounts can't be
     automated — that's Meta's rule). Convert in the Instagram app:
     Settings → Account type and tools → Switch to professional account.
  2. Link it to a Facebook Page (Page settings → Linked accounts → Instagram).
  3. developers.facebook.com → Create App (type: Business) → add the
     "Instagram" product.

Then run:  python scripts/instagram_auth.py
It opens your browser; you approve; tokens are saved to
data/instagram_tokens.json. Restart Astra — instagram_publish,
instagram_comments and instagram_reply come alive.

Note: you must have a role on the app AND on the Facebook Page.
DM tools need Meta Business Verification (advanced access) — until you have
that, publishing and comments work and DMs are clearly explained.
"""
import json
import sys
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

REDIRECT_URI = "http://localhost:8082/"
TOKENS_PATH = Path(__file__).resolve().parent.parent / "data" / "instagram_tokens.json"
SCOPES = ("instagram_basic,instagram_content_publish,"
          "instagram_manage_comments,pages_show_list,pages_read_engagement")
_captured: dict = {}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)
        if "code" in params:
            _captured["code"] = params["code"][0]
            body = b"<h3>Instagram connected!</h3><p>Close this tab and return to the terminal.</p>"
        else:
            body = (b"<h3>Authorization failed</h3><p>Error: "
                    + urllib.parse.urlparse(self.path).query.encode()[:200]
                    + b"</p>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main() -> int:
    print("=" * 62)
    print("  Astra — connect Instagram (business/creator account)")
    print("=" * 62)
    print("(One-time setup — see the prerequisites at the top of this file)\n")

    client_id = input("Facebook App ID: ").strip()
    client_secret = input("Facebook App Secret: ").strip()
    if not client_id or not client_secret:
        print("[X] Both App ID and App Secret are required.")
        return 1

    params = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "response_type": "code",
    })
    auth_url = f"https://www.facebook.com/v22.0/dialog/oauth?{params}"

    print("\nOpening your browser for Facebook/Instagram approval…")
    print(f"(If it doesn't open, visit:\n{auth_url})\n")
    webbrowser.open(auth_url)

    server = HTTPServer(("127.0.0.1", 8082), _Handler)
    server.timeout = 300
    server.handle_request()
    code = _captured.get("code")
    if not code:
        print("[X] No authorization code received.")
        return 1

    # 1. exchange for a short-lived user token
    r = httpx.get("https://graph.facebook.com/v22.0/oauth/access_token", params={
        "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": REDIRECT_URI, "code": code}, timeout=30)
    if r.status_code != 200:
        print(f"[X] Token exchange failed: {r.text[:300]}")
        return 1
    user_token = r.json().get("access_token")

    # 2. find the user's Facebook Pages
    r = httpx.get("https://graph.facebook.com/v22.0/me/accounts",
                  params={"access_token": user_token}, timeout=30)
    if r.status_code != 200:
        print(f"[X] Couldn't list your pages: {r.text[:300]}")
        print("   Make sure you linked your Instagram to a Facebook Page first.")
        return 1
    pages = r.json().get("data") or []
    if not pages:
        print("[X] No Facebook Pages found on this account. Link your Instagram")
        print("    business account to a Page, then re-run this script.")
        return 1

    print(f"\nFound {len(pages)} Page(s):")
    for i, p in enumerate(pages, 1):
        print(f"  {i}. {p.get('name')}  (id {p.get('id')})")
    choice = input("Which page owns your Instagram account? [1]: ").strip() or "1"
    try:
        page = pages[int(choice) - 1]
    except (ValueError, IndexError):
        print("[X] Invalid choice.")
        return 1

    # 3. find the Instagram business account on that page
    r = httpx.get(f"https://graph.facebook.com/v22.0/{page['id']}",
                  params={"fields": "instagram_business_account{id,username}",
                          "access_token": page["access_token"]}, timeout=30)
    if r.status_code != 200:
        print(f"[X] Couldn't read the page: {r.text[:300]}")
        return 1
    ig = (r.json().get("instagram_business_account") or {})
    if not ig.get("id"):
        print("[X] No Instagram business account linked to that page.")
        return 1

    TOKENS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKENS_PATH.write_text(json.dumps({
        "page_token": page["access_token"],
        "page_id": page["id"],
        "ig_user_id": ig["id"],
        "ig_username": ig.get("username", ""),
        "saved_at": time.time(),
    }, indent=2))
    print(f"\n[OK] Instagram connected as @{ig.get('username', 'unknown')}!")
    print("     Tokens saved to data/instagram_tokens.json")
    print("     Restart Astra — instagram_publish, instagram_comments and")
    print("     instagram_reply are live.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
