"""Astra Agent — SQLite storage: users, auth tokens, sessions, messages,
memories, knowledge documents, images, autonomous goals.

Multi-user: every user-facing table has an 'owner' column (the username).
Older databases are migrated automatically on first open.
"""
import json
import sqlite3
import threading
import time
from pathlib import Path

_OWNER_TABLES = ("sessions", "memories", "documents", "images", "goals",
                  "expenses", "todos", "habits", "habit_logs",
                  "personal_goals", "projects", "project_notes",
                  "language_logs", "datasets", "notes", "study_progress",
                  "reminders", "iot_devices", "iot_readings")


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT DEFAULT 'New chat',
                    model TEXT DEFAULT 'auto',
                    created_at REAL,
                    owner TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,           -- user | assistant | tool
                    content TEXT DEFAULT '',
                    tool_meta TEXT DEFAULT NULL,  -- JSON: {name, args, result, kind}
                    model TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_msg_session ON messages(session_id);
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    embedding BLOB,
                    created_at REAL,
                    owner TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    size INTEGER DEFAULT 0,
                    chunks INTEGER DEFAULT 0,
                    created_at REAL,
                    owner TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER NOT NULL,
                    idx INTEGER DEFAULT 0,
                    text TEXT NOT NULL,
                    embedding BLOB
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);
                CREATE TABLE IF NOT EXISTS images (
                    id TEXT PRIMARY KEY,
                    name TEXT DEFAULT '',
                    size INTEGER DEFAULT 0,
                    path TEXT DEFAULT '',
                    description TEXT,
                    created_at REAL,
                    owner TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    amount REAL NOT NULL,
                    category TEXT DEFAULT 'other',
                    note TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS todos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    text TEXT NOT NULL,
                    priority TEXT DEFAULT 'medium',
                    done INTEGER DEFAULT 0,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS habits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    name TEXT NOT NULL,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS habit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    habit_id INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS personal_goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    text TEXT NOT NULL,
                    status TEXT DEFAULT 'active',
                    target_date TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS project_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    owner TEXT DEFAULT '',
                    text TEXT NOT NULL,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS language_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    language TEXT NOT NULL,
                    minutes INTEGER DEFAULT 0,
                    score INTEGER,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS datasets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    name TEXT NOT NULL,
                    text TEXT NOT NULL,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    kind TEXT DEFAULT 'voice',
                    text TEXT NOT NULL,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS study_progress (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    topic TEXT NOT NULL,
                    minutes INTEGER DEFAULT 0,
                    score INTEGER,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    text TEXT NOT NULL,
                    due_at REAL NOT NULL,
                    done INTEGER DEFAULT 0,
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS goals (
                    id TEXT PRIMARY KEY,
                    title TEXT DEFAULT '',
                    goal_text TEXT DEFAULT '',
                    status TEXT DEFAULT 'running',
                    plan TEXT DEFAULT '[]',
                    step_results TEXT DEFAULT '[]',
                    report TEXT,
                    report_file TEXT DEFAULT '',
                    step_i INTEGER DEFAULT -1,
                    step_title TEXT DEFAULT '',
                    error TEXT,
                    created_at REAL,
                    finished_at REAL,
                    owner TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS iot_devices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    name TEXT NOT NULL,
                    dtype TEXT DEFAULT 'other',
                    address TEXT NOT NULL,
                    topic TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS iot_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    device TEXT NOT NULL,
                    value TEXT NOT NULL,
                    unit TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT DEFAULT 'free',
                    permissions TEXT DEFAULT '[]',
                    is_active INTEGER DEFAULT 1,
                    recovery_hash TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE TABLE IF NOT EXISTS auth_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at REAL,
                    expires_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_tokens_user ON auth_tokens(user_id);
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT DEFAULT '',
                    action TEXT NOT NULL,
                    target TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    ip TEXT DEFAULT '',
                    created_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
                CREATE TABLE IF NOT EXISTS usage_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT DEFAULT '',
                    event_type TEXT NOT NULL,
                    model TEXT DEFAULT '',
                    provider TEXT DEFAULT '',
                    tokens_est INTEGER DEFAULT 0,
                    latency_ms INTEGER DEFAULT 0,
                    ok INTEGER DEFAULT 1,
                    created_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_usage_owner ON usage_events(owner, created_at);
                CREATE TABLE IF NOT EXISTS feature_flags (
                    key TEXT PRIMARY KEY,
                    enabled INTEGER DEFAULT 1,
                    tier_min TEXT DEFAULT 'free',
                    description TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS provider_configs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    base_url TEXT DEFAULT '',
                    api_key_env TEXT DEFAULT '',
                    api_key_enc TEXT DEFAULT '',
                    default_model TEXT DEFAULT '',
                    enabled INTEGER DEFAULT 1,
                    priority INTEGER DEFAULT 10,
                    cost_tier TEXT DEFAULT 'free',
                    updated_at REAL
                );
                """
            )
            self._conn.commit()
        self._migrate_owner_columns()
        self._migrate_rbac_and_triggers()

    def _migrate_owner_columns(self) -> None:
        """Add 'owner' columns to tables created before multi-user support."""
        for table in _OWNER_TABLES:
            with self._lock:
                cols = {r["name"] for r in self._conn.execute(
                    f"PRAGMA table_info({table})")}
            if "owner" not in cols:
                with self._lock:
                    self._conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN owner TEXT DEFAULT ''")
                    self._conn.commit()

    def _migrate_rbac_and_triggers(self) -> None:
        """Migrate users table for 4-tier RBAC, seed feature flags, and
        install SQLite triggers that make the permanent owner immutable."""
        with self._lock:
            ucols = {r["name"] for r in self._conn.execute("PRAGMA table_info(users)")}
            if "permissions" not in ucols:
                self._conn.execute("ALTER TABLE users ADD COLUMN permissions TEXT DEFAULT '[]'")
            if "is_active" not in ucols:
                self._conn.execute("ALTER TABLE users ADD COLUMN is_active INTEGER DEFAULT 1")
            if "recovery_hash" not in ucols:
                self._conn.execute("ALTER TABLE users ADD COLUMN recovery_hash TEXT DEFAULT ''")

            # Auto-promote earliest admin to owner if no owner exists yet
            has_owner = self._conn.execute(
                "SELECT 1 FROM users WHERE role='owner' LIMIT 1"
            ).fetchone()
            if not has_owner:
                first_admin = self._conn.execute(
                    "SELECT id FROM users WHERE role='admin' ORDER BY created_at ASC LIMIT 1"
                ).fetchone()
                if first_admin:
                    self._conn.execute(
                        "UPDATE users SET role='owner' WHERE id=?", (first_admin["id"],)
                    )

            # Immutable owner triggers (database-level enforcement)
            self._conn.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS trg_protect_owner_delete
                BEFORE DELETE ON users
                WHEN OLD.role = 'owner'
                BEGIN
                    SELECT RAISE(ABORT, 'permanent owner account cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_protect_owner_demote
                BEFORE UPDATE OF role ON users
                WHEN OLD.role = 'owner' AND NEW.role != 'owner'
                BEGIN
                    SELECT RAISE(ABORT, 'permanent owner role cannot be changed or transferred');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_protect_single_owner_insert
                BEFORE INSERT ON users
                WHEN NEW.role = 'owner'
                     AND EXISTS (SELECT 1 FROM users WHERE role = 'owner')
                BEGIN
                    SELECT RAISE(ABORT, 'only one permanent owner account is allowed');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_protect_single_owner_update
                BEFORE UPDATE OF role ON users
                WHEN NEW.role = 'owner' AND OLD.role != 'owner'
                     AND EXISTS (SELECT 1 FROM users WHERE role = 'owner' AND id != NEW.id)
                BEGIN
                    SELECT RAISE(ABORT, 'cannot promote another user to owner');
                END;
                """
            )

            default_flags = [
                ("chat", 1, "free", "Core AI Chat Assistant"),
                ("research", 1, "free", "Live Web Research & Citations"),
                ("coding", 1, "free", "Programming & Debugging Assistant"),
                ("documents", 1, "free", "Document & File Intelligence"),
                ("data_analysis", 1, "free", "CSV & Excel Data Analysis"),
                ("education", 1, "free", "Education & Learning Tutor"),
                ("voice", 1, "free", "Speech-to-Text & Text-to-Speech"),
                ("image_studio", 1, "free", "AI Image & Creative Studio"),
                ("autonomy", 1, "free", "Autonomous Multi-Step Tasks"),
                ("multi_agent", 1, "free", "15 Specialized Agents & Orchestrator"),
                ("project_zip", 1, "free", "Project ZIP Upload & Code Workspace"),
                ("iot", 1, "free", "IoT & Electronics Hardware Control"),
                ("browser", 1, "free", "Web Navigation & Page Analysis"),
            ]
            for k, en, tier, desc in default_flags:
                self._conn.execute(
                    "INSERT OR IGNORE INTO feature_flags(key, enabled, tier_min, description) "
                    "VALUES (?,?,?,?)",
                    (k, en, tier, desc),
                )
            self._conn.commit()

    def claim_unowned_rows(self, owner: str) -> None:
        """Assign all pre-multi-user data (owner='') to a new owner."""
        with self._lock:
            for table in _OWNER_TABLES:
                self._conn.execute(
                    f"UPDATE {table} SET owner=? WHERE owner=''", (owner,))
            self._conn.commit()

    # ---------- users & auth ----------
    def user_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()
        return row["c"]

    def create_user(self, username: str, password_hash: str, role: str = "user") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO users(username, password_hash, role, created_at) "
                "VALUES (?,?,?,?)",
                (username, password_hash, role, time.time()),
            )
            self._conn.commit()
            return cur.lastrowid

    def get_user_by_username(self, username: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

    def list_users(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM users ORDER BY created_at ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d.pop("password_hash", None)
            out.append(d)
        return out

    def images_for_owner(self, owner: str) -> list[dict]:
        """Image rows (incl. file paths) for one user — used so account
        deletion can also remove the picture files from disk."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, path FROM images WHERE owner=?",
                (owner,)).fetchall()
        return [dict(r) for r in rows]

    def delete_user(self, user_id: int) -> None:
        with self._lock:
            username = None
            row = self._conn.execute(
                "SELECT username, role FROM users WHERE id=?", (user_id,)).fetchone()
            if row:
                if row["role"] == "owner":
                    raise ValueError("permanent owner account cannot be deleted")
                username = row["username"]
            self._conn.execute("DELETE FROM auth_tokens WHERE user_id=?", (user_id,))
            self._conn.execute("DELETE FROM users WHERE id=?", (user_id,))
            if username:
                for table in _OWNER_TABLES:
                    self._conn.execute(
                        f"DELETE FROM {table} WHERE owner=?", (username,))
                # v5.18.1: also clean every meta key that belongs to this
                # user (settings, agent mode, web watches, project state).
                self._conn.execute(
                    "DELETE FROM meta WHERE key LIKE ? OR key LIKE ? "
                    "OR key IN (?, ?, ?, ?)",
                    (f"usersetting:{username}:%",
                     f"webwatch:{username}:%",
                     f"webwatch_index:{username}",
                     f"agent_mode:{username}",
                     f"active_project:{username}",
                     f"riddle:{username}"))
                # messages belong to sessions; remove orphans
                self._conn.execute(
                    "DELETE FROM messages WHERE session_id NOT IN "
                    "(SELECT id FROM sessions)")
                self._conn.execute(
                    "DELETE FROM chunks WHERE doc_id NOT IN "
                    "(SELECT id FROM documents)")
            self._conn.commit()

    def set_password(self, user_id: int, password_hash: str) -> None:
        """Set a new password hash for a user (self-service change)."""
        with self._lock:
            self._conn.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (password_hash, user_id))
            self._conn.commit()

    def reset_user_password(self, username: str, password_hash: str) -> bool:
        """Set a new password for a user and revoke all their login sessions.
        Returns True if the user exists."""
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if row is None:
                return False
            self._conn.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (password_hash, row["id"]))
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE user_id=?", (row["id"],))
            self._conn.commit()
            return True

    def tokens_for_user(self, user_id: int) -> list[dict]:
        """Active login sessions (tokens) for a user, newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT token_hash, created_at, expires_at FROM auth_tokens "
                "WHERE user_id=? AND expires_at > ? ORDER BY created_at DESC",
                (user_id, time.time())).fetchall()
        return [dict(r) for r in rows]

    def delete_tokens_except(self, user_id: int, keep_hash: str) -> None:
        """Revoke every login session of a user except the given one
        (used after a password change)."""
        with self._lock:
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE user_id=? AND token_hash != ?",
                (user_id, keep_hash))
            self._conn.commit()

    def admin_count(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role IN ('admin', 'owner')"
            ).fetchone()
        return int(row["n"]) if row else 0

    def add_token(self, user_id: int, token_hash: str,
                  ttl_days: float = 30.0) -> None:
        with self._lock:
            now = time.time()
            self._conn.execute(
                "INSERT INTO auth_tokens(token_hash, user_id, created_at, expires_at) "
                "VALUES (?,?,?,?)",
                (token_hash, user_id, now, now + ttl_days * 86400),
            )
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE expires_at < ?", (now,))
            self._conn.commit()

    def get_user_by_token(self, token_hash: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT u.* FROM auth_tokens t JOIN users u ON u.id = t.user_id "
                "WHERE t.token_hash=? AND t.expires_at > ?",
                (token_hash, time.time()),
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def revoke_token(self, token_hash: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE token_hash=?", (token_hash,))
            self._conn.commit()

    def revoke_token_prefix(self, user_id: int, prefix: str) -> None:
        """Revoke a user's sessions whose token hash starts with `prefix`
        (the UI shows only a short prefix of each token)."""
        with self._lock:
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE user_id=? AND token_hash LIKE ?",
                (user_id, prefix + "%"))
            self._conn.commit()

    # ---------- sessions ----------
    def create_session(self, session_id: str, title: str = "New chat",
                       owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO sessions(id, title, model, created_at, owner) "
                "VALUES (?,?,?,?,?)",
                (session_id, title, "auto", time.time(), owner),
            )
            self._conn.commit()

    def list_sessions(self, owner: str = "") -> list[dict]:
        with self._lock:
            if owner:
                rows = self._conn.execute(
                    "SELECT * FROM sessions WHERE owner=? ORDER BY created_at DESC",
                    (owner,)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM sessions ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def get_session(self, session_id: str, owner: str | None = None) -> dict | None:
        with self._lock:
            if owner is not None:
                row = self._conn.execute(
                    "SELECT * FROM sessions WHERE id=? AND owner=?",
                    (session_id, owner)).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        return dict(row) if row else None

    def set_session_title(self, session_id: str, title: str, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET title=? WHERE id=? AND owner=?",
                (title, session_id, owner))
            self._conn.commit()

    def set_session_model(self, session_id: str, model: str, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET model=? WHERE id=? AND owner=?",
                (model, session_id, owner))
            self._conn.commit()

    def delete_session(self, session_id: str, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM sessions WHERE id=? AND owner=?", (session_id, owner))
            self._conn.execute(
                "DELETE FROM messages WHERE session_id=?", (session_id,))
            self._conn.commit()

    # ---------- messages ----------
    def add_message(self, session_id: str, role: str, content: str,
                    tool_meta: dict | None = None, model: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO messages(session_id, role, content, tool_meta, model, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (session_id, role, content,
                 json.dumps(tool_meta) if tool_meta else None, model, time.time()),
            )
            self._conn.commit()
            return cur.lastrowid

    def get_messages(self, session_id: str, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM (SELECT * FROM messages WHERE session_id=? "
                "ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
                (session_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if d.get("tool_meta"):
                try:
                    d["tool_meta"] = json.loads(d["tool_meta"])
                except Exception:
                    d["tool_meta"] = None
            out.append(d)
        return out

    def count_messages(self, session_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM messages WHERE session_id=?", (session_id,)
            ).fetchone()
        return row["c"]

    # ---------- memories ----------
    def add_memory(self, text: str, embedding: list[float], owner: str = "") -> int:
        blob = json.dumps(embedding)
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO memories(text, embedding, created_at, owner) VALUES (?,?,?,?)",
                (text, blob, time.time(), owner),
            )
            self._conn.commit()
            return cur.lastrowid

    def all_memories(self, owner: str = "") -> list[dict]:
        with self._lock:
            if owner:
                rows = self._conn.execute(
                    "SELECT id, text, embedding FROM memories WHERE owner=? "
                    "ORDER BY id DESC LIMIT 2000", (owner,)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT id, text, embedding FROM memories ORDER BY id DESC LIMIT 2000"
                ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["embedding"] = json.loads(d["embedding"]) if d["embedding"] else None
            out.append(d)
        return out

    def delete_memory(self, memory_id: int, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM memories WHERE id=? AND owner=?", (memory_id, owner))
            self._conn.commit()

    def clear_memories(self, owner: str = "") -> None:
        with self._lock:
            if owner:
                self._conn.execute("DELETE FROM memories WHERE owner=?", (owner,))
            else:
                self._conn.execute("DELETE FROM memories")
            self._conn.commit()

    # ---------- knowledge documents ----------
    def add_document(self, name: str, size: int, chunks: int, owner: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO documents(name, size, chunks, created_at, owner) "
                "VALUES (?,?,?,?,?)",
                (name, size, chunks, time.time(), owner),
            )
            self._conn.commit()
            return cur.lastrowid

    def all_documents(self, owner: str = "") -> list[dict]:
        with self._lock:
            if owner:
                rows = self._conn.execute(
                    "SELECT * FROM documents WHERE owner=? ORDER BY created_at DESC",
                    (owner,)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def get_document(self, doc_id: int, owner: str | None = None) -> dict | None:
        with self._lock:
            if owner is not None:
                row = self._conn.execute(
                    "SELECT * FROM documents WHERE id=? AND owner=?",
                    (doc_id, owner)).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        return dict(row) if row else None

    def update_document_chunks(self, doc_id: int, chunks: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE documents SET chunks=? WHERE id=?", (chunks, doc_id)
            )
            self._conn.commit()

    def delete_document(self, doc_id: int, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM documents WHERE id=? AND owner=?", (doc_id, owner))
            self._conn.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))
            self._conn.commit()

    def add_chunk(self, doc_id: int, idx: int, text: str, embedding: list[float]) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO chunks(doc_id, idx, text, embedding) VALUES (?,?,?,?)",
                (doc_id, idx, text, json.dumps(embedding)),
            )
            self._conn.commit()
            return cur.lastrowid

    def all_chunks(self, owner: str = "") -> list[dict]:
        """All chunks, joined with document names (optionally one owner's)."""
        with self._lock:
            if owner:
                rows = self._conn.execute(
                    "SELECT c.id, c.doc_id, c.text, c.embedding, d.name "
                    "FROM chunks c JOIN documents d ON d.id = c.doc_id "
                    "WHERE d.owner=?", (owner,)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT c.id, c.doc_id, c.text, c.embedding, d.name "
                    "FROM chunks c JOIN documents d ON d.id = c.doc_id").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["embedding"] = json.loads(d["embedding"]) if d["embedding"] else None
            out.append(d)
        return out

    def doc_chunks(self, doc_id: int, owner: str = "") -> list[dict]:
        """All chunks of one document, in order (v4.0.0)."""
        with self._lock:
            if owner:
                rows = self._conn.execute(
                    "SELECT c.id, c.doc_id, c.text FROM chunks c "
                    "JOIN documents d ON d.id = c.doc_id "
                    "WHERE c.doc_id=? AND d.owner=? ORDER BY c.id",
                    (int(doc_id), owner)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT id, doc_id, text FROM chunks "
                    "WHERE doc_id=? ORDER BY id", (int(doc_id),)).fetchall()
        return [dict(r) for r in rows]

    # ---------- vision images ----------
    def add_image(self, image_id: str, name: str, size: int, path: str,
                  description: str | None, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO images(id, name, size, path, description, "
                "created_at, owner) VALUES (?,?,?,?,?,?,?)",
                (image_id, name, size, path, description, time.time(), owner),
            )
            self._conn.commit()

    def get_image(self, image_id: str, owner: str | None = None) -> dict | None:
        with self._lock:
            if owner is not None:
                row = self._conn.execute(
                    "SELECT * FROM images WHERE id=? AND owner=?",
                    (image_id, owner)).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM images WHERE id=?", (image_id,)).fetchone()
        return dict(row) if row else None

    def all_images(self, owner: str = "") -> list[dict]:
        with self._lock:
            if owner:
                rows = self._conn.execute(
                    "SELECT * FROM images WHERE owner=? ORDER BY created_at DESC LIMIT 500",
                    (owner,)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM images ORDER BY created_at DESC LIMIT 500").fetchall()
        return [dict(r) for r in rows]

    def delete_image(self, image_id: str, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM images WHERE id=? AND owner=?", (image_id, owner))
            self._conn.commit()

    # ---------- autonomous goals ----------
    def create_goal(self, goal_id: str, title: str, goal_text: str,
                    owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO goals(id, title, goal_text, status, created_at, owner) "
                "VALUES (?,?,?,?,?,?)",
                (goal_id, title, goal_text, "running", time.time(), owner),
            )
            self._conn.commit()

    def list_goals(self, owner: str = "") -> list[dict]:
        with self._lock:
            sql = (
                "SELECT id, title, status, step_i, step_title, report_file, error, "
                "created_at, finished_at, owner, "
                "(SELECT COUNT(*) FROM json_each(plan)) AS total_steps, "
                "(SELECT COUNT(*) FROM json_each(step_results)) AS done_steps "
                "FROM goals"
            )
            if owner:
                sql += " WHERE owner=? ORDER BY created_at DESC"
                rows = self._conn.execute(sql, (owner,)).fetchall()
            else:
                sql += " ORDER BY created_at DESC"
                rows = self._conn.execute(sql).fetchall()
        return [dict(r) for r in rows]

    def get_goal(self, goal_id: str, owner: str | None = None) -> dict | None:
        with self._lock:
            if owner is not None:
                row = self._conn.execute(
                    "SELECT * FROM goals WHERE id=? AND owner=?",
                    (goal_id, owner)).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        for key in ("plan", "step_results"):
            try:
                d[key] = json.loads(d[key] or "[]")
            except Exception:
                d[key] = []
        return d

    def set_goal_plan(self, goal_id: str, steps: list[dict]) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE goals SET plan=? WHERE id=?",
                (json.dumps(steps), goal_id),
            )
            self._conn.commit()

    def set_goal_status(self, goal_id: str, status: str,
                        step_i: int = -1, step_title: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE goals SET status=?, step_i=?, step_title=? WHERE id=?",
                (status, step_i, step_title, goal_id),
            )
            self._conn.commit()


    # ------------------------------------------------ projects (v5.3) -----
    def add_project(self, owner: str, name: str,
                    description: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO projects (owner, name, description, created_at) "
                "VALUES (?, ?, ?, ?)", (owner, name, description, time.time()))
            return int(cur.lastrowid)

    def all_projects(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, description, created_at FROM projects "
                "WHERE owner=? ORDER BY id DESC LIMIT 200", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def get_project(self, pid: int, owner: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, description FROM projects "
                "WHERE id=? AND owner=?", (int(pid), owner)).fetchone()
        return dict(row) if row else None

    def add_project_note(self, project_id: int, owner: str, text: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO project_notes (project_id, owner, text, created_at) "
                "VALUES (?, ?, ?, ?)", (int(project_id), owner, text, time.time()))
            return int(cur.lastrowid)

    def project_notes(self, project_id: int, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, created_at FROM project_notes "
                "WHERE project_id=? AND owner=? ORDER BY id DESC LIMIT 300",
                (int(project_id), owner)).fetchall()
        return [dict(r) for r in rows]


    # ------------------------------------------------ language (v5.0) ----
    def add_language_log(self, owner: str, language: str, minutes: int,
                         score: int | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO language_logs (owner, language, minutes, score, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner, language, int(minutes), score, time.time()))
            return int(cur.lastrowid)

    def language_logs(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT language, minutes, score, created_at FROM language_logs "
                "WHERE owner=? ORDER BY created_at DESC LIMIT 1000",
                (owner,)).fetchall()
        return [dict(r) for r in rows]


    # ------------------------------------------------ productivity (v4.9) -
    def add_todo(self, owner: str, text: str, priority: str = "medium") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO todos (owner, text, priority, done, created_at) "
                "VALUES (?, ?, ?, 0, ?)", (owner, text, priority, time.time()))
            return int(cur.lastrowid)

    def all_todos(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, priority, done FROM todos "
                "WHERE owner=? ORDER BY done, id DESC LIMIT 200",
                (owner,)).fetchall()
        return [dict(r) for r in rows]

    def set_todo_done(self, tid: int, owner: str = "", done: int = 1) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE todos SET done=? WHERE id=? AND owner=?",
                (int(done), int(tid), owner))

    def delete_todo(self, tid: int, owner: str = "") -> None:
        with self._lock:
            self._conn.execute("DELETE FROM todos WHERE id=? AND owner=?",
                               (int(tid), owner))

    def add_habit(self, owner: str, name: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO habits (owner, name, created_at) VALUES (?, ?, ?)",
                (owner, name, time.time()))
            return int(cur.lastrowid)

    def all_habits(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, created_at FROM habits WHERE owner=? "
                "ORDER BY id", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def log_habit(self, habit_id: int, date_s: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO habit_logs (habit_id, date, created_at) "
                "VALUES (?, ?, ?)", (int(habit_id), date_s, time.time()))

    def habit_logs(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT l.habit_id, l.date FROM habit_logs l "
                "JOIN habits h ON h.id = l.habit_id WHERE h.owner=? "
                "ORDER BY l.date DESC LIMIT 2000", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def add_personal_goal(self, owner: str, text: str,
                          target_date: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO personal_goals (owner, text, status, target_date, created_at) "
                "VALUES (?, ?, 'active', ?, ?)", (owner, text, target_date, time.time()))
            return int(cur.lastrowid)

    def all_personal_goals(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, status, target_date FROM personal_goals "
                "WHERE owner=? ORDER BY id DESC LIMIT 200", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def set_personal_goal_status(self, gid: int, owner: str = "",
                                 status: str = "done") -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE personal_goals SET status=? WHERE id=? AND owner=?",
                (status, int(gid), owner))


    # ------------------------------------------------ datasets (v4.6) ----
    def add_dataset(self, owner: str, name: str, text: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO datasets (owner, name, text, created_at) "
                "VALUES (?, ?, ?, ?)", (owner, name, text, time.time()))
            return int(cur.lastrowid)

    def all_datasets(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, text, created_at FROM datasets "
                "WHERE owner=? ORDER BY id DESC LIMIT 100", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def get_dataset(self, ds_id: int, owner: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, text FROM datasets WHERE id=? AND owner=?",
                (int(ds_id), owner)).fetchone()
        return dict(row) if row else None


    # ------------------------------------------------ notes (v4.3) --------
    def add_note(self, owner: str, text: str, kind: str = "voice") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO notes (owner, kind, text, created_at) "
                "VALUES (?, ?, ?, ?)", (owner, kind, text, time.time()))
            return int(cur.lastrowid)

    def all_notes(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, kind, text, created_at FROM notes "
                "WHERE owner=? ORDER BY id DESC LIMIT 200", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def delete_note(self, note_id: int, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM notes WHERE id=? AND owner=?",
                (int(note_id), owner))


    # ------------------------------------------------ study (v3.8) -------
    def add_study_progress(self, owner: str, topic: str, minutes: int,
                           score: int | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO study_progress (owner, topic, minutes, score, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner, topic, int(minutes), score, time.time()))
            return int(cur.lastrowid)

    def study_progress_since(self, owner: str, since_ts: float) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT topic, minutes, score, created_at FROM study_progress "
                "WHERE owner=? AND created_at>=? ORDER BY created_at DESC LIMIT 500",
                (owner, since_ts)).fetchall()
        return [dict(r) for r in rows]


    # ------------------------------------------------ expenses (v3.2) ----
    def add_expense(self, owner: str, amount: float, category: str,
                    note: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO expenses (owner, amount, category, note, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner, float(amount), category, note, time.time()))
            return int(cur.lastrowid)

    def expenses_since(self, owner: str, since_ts: float) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT amount, category, note, created_at FROM expenses "
                "WHERE owner=? AND created_at>=? ORDER BY created_at DESC LIMIT 500",
                (owner, since_ts)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------ meta (v3.2) ----------
    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value))

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return str(row["value"]) if row else default

    def meta_prefix(self, prefix: str) -> list[tuple[str, str]]:
        """All (key, value) pairs whose key starts with `prefix`."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT key, value FROM meta WHERE key LIKE ? ORDER BY key",
                (prefix + "%",)).fetchall()
        return [(str(r["key"]), str(r["value"])) for r in rows]


    # ------------------------------------------------ reminders (v3.0) ----
    def add_reminder(self, owner: str, text: str, due_at: float) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO reminders (owner, text, due_at, done, created_at) "
                "VALUES (?, ?, ?, 0, ?)",
                (owner, text, due_at, time.time()))
            return int(cur.lastrowid)

    def due_reminders(self, owner: str, now: float | None = None) -> list[dict]:
        """Reminders whose time has come and that were not delivered yet."""
        now = time.time() if now is None else now
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, due_at FROM reminders "
                "WHERE owner=? AND done=0 AND due_at<=? ORDER BY due_at",
                (owner, now)).fetchall()
        return [dict(r) for r in rows]

    def all_reminders(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, due_at, done FROM reminders "
                "WHERE owner=? ORDER BY due_at LIMIT 200", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def mark_reminders_done(self, ids: list[int], owner: str = "") -> None:
        if not ids:
            return
        with self._lock:
            self._conn.executemany(
                "UPDATE reminders SET done=1 WHERE id=?",
                [(int(i),) for i in ids])

    def delete_reminder(self, rid: int, owner: str = "") -> None:
        with self._lock:
            self._conn.execute("DELETE FROM reminders WHERE id=? AND owner=?",
                               (int(rid), owner))

    # ------------------------------------------------ iot devices (v5.7) ---
    def add_iot_device(self, owner: str, name: str, dtype: str,
                       address: str, topic: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO iot_devices (owner, name, dtype, address, topic, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (owner, name, dtype, address, topic, time.time()))
            return int(cur.lastrowid)

    def iot_devices(self, owner: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, dtype, address, topic, created_at "
                "FROM iot_devices WHERE owner=? ORDER BY id", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def get_iot_device(self, owner: str, name: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, dtype, address, topic, created_at "
                "FROM iot_devices WHERE owner=? AND name=?",
                (owner, name)).fetchone()
        return dict(row) if row else None

    def delete_iot_device(self, owner: str, name: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM iot_devices WHERE owner=? AND name=?",
                (owner, name))
            return cur.rowcount > 0

    def add_iot_reading(self, owner: str, device: str, value: str,
                        unit: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO iot_readings (owner, device, value, unit, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner, device, value, unit, time.time()))

    def iot_readings(self, owner: str, device: str = "",
                     limit: int = 20) -> list[dict]:
        with self._lock:
            if device:
                rows = self._conn.execute(
                    "SELECT device, value, unit, created_at FROM iot_readings "
                    "WHERE owner=? AND device=? ORDER BY id DESC LIMIT ?",
                    (owner, device, int(limit))).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT device, value, unit, created_at FROM iot_readings "
                    "WHERE owner=? ORDER BY id DESC LIMIT ?",
                    (owner, int(limit))).fetchall()
        return [dict(r) for r in rows]



    def add_goal_step_result(self, goal_id: str, i: int, title: str,
                             result: str) -> None:
        with self._lock:
            row = self._conn.execute(
                "SELECT step_results FROM goals WHERE id=?", (goal_id,)
            ).fetchone()
            try:
                results = json.loads(row["step_results"] or "[]")
            except Exception:
                results = []
            results = [r for r in results if r.get("i") != i]
            results.append({"i": i, "title": title, "result": result})
            self._conn.execute(
                "UPDATE goals SET step_results=? WHERE id=?",
                (json.dumps(results), goal_id),
            )
            self._conn.commit()

    def finish_goal(self, goal_id: str, report: str, report_file: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE goals SET status='done', report=?, report_file=?, "
                "finished_at=? WHERE id=?",
                (report, report_file, time.time(), goal_id),
            )
            self._conn.commit()

    def fail_goal(self, goal_id: str, error: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE goals SET status='failed', error=?, finished_at=? WHERE id=?",
                (error, time.time(), goal_id),
            )
            self._conn.commit()

    def delete_goal(self, goal_id: str, owner: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM goals WHERE id=? AND owner=?", (goal_id, owner))
            self._conn.commit()

    def mark_interrupted_goals(self) -> None:
        """Any goal still 'running' when the server boots was interrupted."""
        with self._lock:
            self._conn.execute(
                "UPDATE goals SET status='failed', "
                "error='Interrupted by server restart', finished_at=? "
                "WHERE status='running'",
                (time.time(),),
            )
            self._conn.commit()

    # ---------- admin stats ----------
    def admin_stats(self) -> dict:
        with self._lock:
            def count(sql: str, args: tuple = ()) -> int:
                return self._conn.execute(sql, args).fetchone()["c"]

            # NOTE: never call other public methods here — they re-acquire
            # the non-reentrant lock and would deadlock.
            users = [dict(r) for r in self._conn.execute(
                "SELECT * FROM users ORDER BY created_at ASC")]
            for u in users:
                u.pop("password_hash", None)
            per_user = []
            for u in users:
                uname = u["username"]
                per_user.append({
                    "username": uname,
                    "role": u["role"],
                    "sessions": count("SELECT COUNT(*) AS c FROM sessions WHERE owner=?", (uname,)),
                    "messages": count(
                        "SELECT COUNT(*) AS c FROM messages m JOIN sessions s ON s.id=m.session_id "
                        "WHERE s.owner=?", (uname,)),
                    "memories": count("SELECT COUNT(*) AS c FROM memories WHERE owner=?", (uname,)),
                    "documents": count("SELECT COUNT(*) AS c FROM documents WHERE owner=?", (uname,)),
                    "images": count("SELECT COUNT(*) AS c FROM images WHERE owner=?", (uname,)),
                    "goals": count("SELECT COUNT(*) AS c FROM goals WHERE owner=?", (uname,)),
                })
            return {
                "users": per_user,
                "totals": {
                    "sessions": count("SELECT COUNT(*) AS c FROM sessions"),
                    "messages": count("SELECT COUNT(*) AS c FROM messages"),
                    "memories": count("SELECT COUNT(*) AS c FROM memories"),
                    "documents": count("SELECT COUNT(*) AS c FROM documents"),
                    "images": count("SELECT COUNT(*) AS c FROM images"),
                    "goals": count("SELECT COUNT(*) AS c FROM goals"),
                },
            }

    # ---------- permanent owner, RBAC, audit, usage, flags, providers ----------
    def get_owner_user(self) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE role='owner' LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def update_user_access(self, user_id: int, role: str | None = None,
                           permissions_json: str | None = None,
                           is_active: int | None = None) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE id=?", (user_id,)
            ).fetchone()
            if not row:
                return None
            if row["role"] == "owner":
                raise ValueError("permanent owner privileges cannot be modified")
            if role == "owner":
                raise ValueError("cannot assign owner role to another user")
            new_role = role if role is not None else row["role"]
            new_perms = permissions_json if permissions_json is not None else (row["permissions"] or "[]")
            new_active = int(is_active) if is_active is not None else int(row["is_active"] if row["is_active"] is not None else 1)
            self._conn.execute(
                "UPDATE users SET role=?, permissions=?, is_active=? WHERE id=?",
                (new_role, new_perms, new_active, user_id),
            )
            if not new_active:
                self._conn.execute("DELETE FROM auth_tokens WHERE user_id=?", (user_id,))
            self._conn.commit()
            updated = self._conn.execute(
                "SELECT * FROM users WHERE id=?", (user_id,)
            ).fetchone()
        d = dict(updated)
        d.pop("password_hash", None)
        d.pop("recovery_hash", None)
        return d

    def set_owner_recovery_hash(self, user_id: int, recovery_hash: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE users SET recovery_hash=? WHERE id=? AND role='owner'",
                (recovery_hash, user_id),
            )
            self._conn.commit()

    def add_audit_log(self, actor: str, action: str, target: str = "",
                      details: str = "", ip: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit_logs(actor, action, target, details, ip, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (actor, action, target, details[:1000], ip, time.time()),
            )
            self._conn.commit()

    def list_audit_logs(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(500, int(limit))),),
            ).fetchall()
        return [dict(r) for r in rows]

    def log_usage(self, owner: str, event_type: str, model: str = "",
                  provider: str = "", tokens_est: int = 0,
                  latency_ms: int = 0, ok: bool = True) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO usage_events(owner, event_type, model, provider, "
                "tokens_est, latency_ms, ok, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (owner, event_type, model, provider, int(tokens_est),
                 int(latency_ms), 1 if ok else 0, time.time()),
            )
            self._conn.commit()

    def usage_summary(self, hours: int = 24) -> dict:
        since = time.time() - hours * 3600
        with self._lock:
            total = self._conn.execute(
                "SELECT COUNT(*) AS c, COALESCE(SUM(tokens_est),0) AS tok, "
                "COALESCE(AVG(latency_ms),0) AS lat FROM usage_events WHERE created_at>=?",
                (since,),
            ).fetchone()
            by_model = [dict(r) for r in self._conn.execute(
                "SELECT model, provider, COUNT(*) AS calls, "
                "COALESCE(SUM(tokens_est),0) AS tokens, "
                "COALESCE(AVG(latency_ms),0) AS avg_ms, "
                "SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END) AS errors "
                "FROM usage_events WHERE created_at>=? GROUP BY model, provider "
                "ORDER BY calls DESC",
                (since,),
            ).fetchall()]
            by_user = [dict(r) for r in self._conn.execute(
                "SELECT owner, COUNT(*) AS calls, COALESCE(SUM(tokens_est),0) AS tokens "
                "FROM usage_events WHERE created_at>=? GROUP BY owner ORDER BY calls DESC",
                (since,),
            ).fetchall()]
        return {
            "window_hours": hours,
            "total_calls": int(total["c"]),
            "total_tokens_est": int(total["tok"]),
            "avg_latency_ms": round(float(total["lat"]), 1),
            "by_model": by_model,
            "by_user": by_user,
        }

    def list_feature_flags(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM feature_flags ORDER BY key ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_feature_flag(self, key: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM feature_flags WHERE key=?", (key,)
            ).fetchone()
        return dict(row) if row else None

    def set_feature_flag(self, key: str, enabled: bool | None = None,
                         tier_min: str | None = None) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM feature_flags WHERE key=?", (key,)
            ).fetchone()
            if not row:
                return None
            new_en = int(enabled) if enabled is not None else int(row["enabled"])
            new_tier = tier_min if tier_min is not None else row["tier_min"]
            self._conn.execute(
                "UPDATE feature_flags SET enabled=?, tier_min=? WHERE key=?",
                (new_en, new_tier, key),
            )
            self._conn.commit()
            out = self._conn.execute(
                "SELECT * FROM feature_flags WHERE key=?", (key,)
            ).fetchone()
        return dict(out)

    def list_provider_configs(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM provider_configs ORDER BY priority ASC, id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def upsert_provider_config(self, pid: str, name: str, kind: str,
                               base_url: str = "", api_key_env: str = "",
                               api_key_enc: str = "", default_model: str = "",
                               enabled: bool = True, priority: int = 10,
                               cost_tier: str = "free") -> dict:
        with self._lock:
            self._conn.execute(
                "INSERT INTO provider_configs(id, name, kind, base_url, api_key_env, "
                "api_key_enc, default_model, enabled, priority, cost_tier, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind, "
                "base_url=excluded.base_url, api_key_env=excluded.api_key_env, "
                "api_key_enc=CASE WHEN excluded.api_key_enc='' THEN provider_configs.api_key_enc ELSE excluded.api_key_enc END, "
                "default_model=excluded.default_model, enabled=excluded.enabled, "
                "priority=excluded.priority, cost_tier=excluded.cost_tier, updated_at=excluded.updated_at",
                (pid, name, kind, base_url, api_key_env, api_key_enc,
                 default_model, 1 if enabled else 0, int(priority), cost_tier, time.time()),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM provider_configs WHERE id=?", (pid,)
            ).fetchone()
        return dict(row)

    def delete_provider_config(self, pid: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM provider_configs WHERE id=?", (pid,))
            self._conn.commit()

    def db_table_stats(self) -> list[dict]:
        with self._lock:
            tables = [r["name"] for r in self._conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()]
            out = []
            for t in tables:
                c = self._conn.execute(f"SELECT COUNT(*) AS c FROM {t}").fetchone()["c"]
                out.append({"table": t, "rows": int(c)})
        return out

    def vacuum_db(self) -> None:
        with self._lock:
            self._conn.execute("VACUUM")
