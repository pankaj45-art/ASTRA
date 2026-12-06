"""Astra Agent — reset a forgotten password (local tool, no server needed).

Run:  python scripts/reset_password.py
   or double-click  reset_password.bat

It shows the accounts in this Astra, asks which one to reset, and sets a new
password (typing is hidden). All old login sessions for that user are revoked.

If there are NO accounts yet, it offers to delete the database so you can
start fresh with a brand-new admin account.
"""
import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import auth as auth_mod
from app.db import Database


def main() -> int:
    print("=" * 58)
    print("  Astra Agent - password reset")
    print("=" * 58)
    db_path = Path(os.environ.get("ASTRA_DB", ROOT / "data" / "astra.db"))
    if not db_path.exists():
        print(f"\n[!] No database found at:\n    {db_path}")
        print("    If Astra has never been started in this folder, start it once")
        print("    and create your account - you won't need this tool.")
        return 1

    db = Database(db_path)
    users = db.list_users()
    if not users:
        print("\nNo accounts found in this Astra yet.")
        ans = input("Delete the database so you can start fresh? (y/N): ").strip().lower()
        if ans == "y":
            db_path.unlink()
            print("[OK] Database deleted.")
            print("     Restart start.bat and create a brand-new admin account.")
        return 0

    print("\nAccounts in this Astra:")
    for u in users:
        print(f"  - {u['username']}  ({u['role']})")

    # ---- which account ----
    if len(sys.argv) >= 2 and sys.argv[1] != "-":
        username = sys.argv[1].strip()
        print(f"\nResetting password for: {username}")
    elif len(users) == 1:
        username = users[0]["username"]
        ans = input(f"\nReset the password for '{username}'? (Y/n): ").strip().lower()
        if ans == "n":
            return 0
    else:
        username = input("\nWhich username's password to reset? ").strip()

    user = db.get_user_by_username(username)
    if user is None:
        print(f"\n[X] No account named '{username}'.")
        return 1

    # ---- new password ----
    if len(sys.argv) >= 3:
        new_password = sys.argv[2]
        print("(using password given on the command line)")
    else:
        new_password = getpass.getpass(f"\nNew password for '{username}' (min 6 chars, hidden): ")
        confirm = getpass.getpass("Type it again to confirm: ")
        if new_password != confirm:
            print("\n[X] The two passwords didn't match. Nothing changed.")
            return 1

    if len(new_password) < 6:
        print("\n[X] Password must be at least 6 characters. Nothing changed.")
        return 1

    if not db.reset_user_password(username, auth_mod.hash_password(new_password)):
        print(f"\n[X] Could not update '{username}'.")
        return 1

    print("\n[OK] Password changed!")
    print("     - close the Astra black window (if it's open)")
    print("     - double-click start.bat again")
    print("     - log in with your NEW password")
    print("\nTip: write the new password down somewhere safe this time. :)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
