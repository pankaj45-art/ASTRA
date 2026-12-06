"""Astra Agent — backup tool.

Creates a timestamped zip containing:
  - a consistent snapshot of astra.db (SQLite backup API, safe while running)
  - every user's workspace files
  - uploaded images and voice caches (optional)

Run:  python scripts/backup.py            → saves to backups/
      python scripts/backup.py --list     → list existing backups
      python scripts/backup.py --restore backups/astra-backup-XXX.zip
"""
import argparse
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "astra.db"
BACKUP_DIR = ROOT / "backups"
KEEP = 10  # prune to this many backups


def _snapshot_db() -> Path:
    """Copy the live SQLite DB safely (works while the server is running)."""
    if not DB_PATH.exists():
        return None
    src = sqlite3.connect(str(DB_PATH))
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    dst = sqlite3.connect(tmp.name)
    src.backup(dst)
    src.close()
    dst.close()
    return Path(tmp.name)


def _iter_files(folder: Path):
    if not folder.exists():
        return
    for f in sorted(folder.rglob("*")):
        if f.is_file():
            yield f


def make_backup() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = BACKUP_DIR / f"astra-backup-{stamp}.zip"

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        # database snapshot
        db_snap = _snapshot_db()
        if db_snap:
            zf.write(db_snap, "astra.db")
            db_snap.unlink(missing_ok=True)
        # user workspaces (reports, files)
        for f in _iter_files(ROOT / "data" / "workspace"):
            zf.write(f, str(f.relative_to(ROOT)))
        # uploaded images
        for f in _iter_files(ROOT / "data" / "uploads"):
            zf.write(f, str(f.relative_to(ROOT)))

    # prune old backups
    backups = sorted(BACKUP_DIR.glob("astra-backup-*.zip"))
    for old in backups[:-KEEP]:
        old.unlink(missing_ok=True)

    size_kb = out.stat().st_size / 1024
    print(f"[OK] Backup created: {out.name} ({size_kb:.0f} KB)")
    print(f"     Backups kept: {min(len(backups), KEEP)}")
    return out


def restore_backup(zip_path: Path) -> None:
    if not zip_path.exists():
        print(f"[X] Backup not found: {zip_path}")
        sys.exit(1)
    print(f"[..] Restoring {zip_path.name} …")
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        # restore DB
        if "astra.db" in names:
            zf.extract("astra.db", ROOT / "data")
            print("[OK] astra.db restored")
        # restore files
        for name in names:
            if name.startswith("data/") and name != "astra.db":
                zf.extract(name, ROOT)
        print("[OK] workspace/uploads restored")
    print("Done. Restart Astra with start.bat / start.sh.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Astra Agent backups")
    parser.add_argument("--list", action="store_true", help="list existing backups")
    parser.add_argument("--restore", metavar="ZIP", help="restore from a backup zip")
    args = parser.parse_args()

    if args.list:
        backups = sorted(BACKUP_DIR.glob("astra-backup-*.zip"), reverse=True)
        if not backups:
            print("No backups yet. Run: python scripts/backup.py")
            return 0
        for b in backups:
            print(f"{b.name}  ({b.stat().st_size // 1024} KB)")
        return 0
    if args.restore:
        restore_backup(Path(args.restore))
        return 0
    make_backup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
