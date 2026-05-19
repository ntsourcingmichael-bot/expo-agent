"""SQLite storage for leads and session data — survives restarts."""

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "expo_agent.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


_lock = threading.Lock()
_conn = _get_conn()


def _init_db():
    with _lock:
        _conn.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                company TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                source TEXT DEFAULT 'web',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_meta (
                session_id TEXT PRIMARY KEY,
                profile_json TEXT DEFAULT '{}',
                phase TEXT DEFAULT 'profiling',
                message_count INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_conv_session ON conversations(session_id);
            CREATE INDEX IF NOT EXISTS idx_leads_created ON leads(created_at);
        """)


_init_db()


def save_lead(session_id: str, name: str, company: str,
              phone: str = "", email: str = "", source: str = "web"):
    now = datetime.utcnow().isoformat()
    with _lock:
        _conn.execute(
            """INSERT INTO leads (session_id, name, company, phone, email, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(session_id) DO UPDATE SET
                 name=excluded.name, company=excluded.company,
                 phone=excluded.phone, email=excluded.email, updated_at=excluded.updated_at""",
            (session_id, name, company, phone, email, source, now, now),
        )
        _conn.commit()


def save_message(session_id: str, role: str, content: str):
    now = datetime.utcnow().isoformat()
    with _lock:
        _conn.execute(
            "INSERT INTO conversations (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, now),
        )
        _conn.execute(
            """INSERT INTO session_meta (session_id, message_count, updated_at)
               VALUES (?, 1, ?)
               ON CONFLICT(session_id) DO UPDATE SET
                 message_count = message_count + 1, updated_at = ?""",
            (session_id, now, now),
        )
        _conn.commit()


def update_session_meta(session_id: str, profile: dict, phase: str):
    now = datetime.utcnow().isoformat()
    with _lock:
        _conn.execute(
            """INSERT INTO session_meta (session_id, profile_json, phase, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(session_id) DO UPDATE SET
                 profile_json = ?, phase = ?, updated_at = ?""",
            (session_id, json.dumps(profile, ensure_ascii=False), phase, now,
             json.dumps(profile, ensure_ascii=False), phase, now),
        )
        _conn.commit()


def get_message_count(session_id: str) -> int:
    row = _conn.execute(
        "SELECT message_count FROM session_meta WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    return row["message_count"] if row else 0


def get_all_leads(limit: int = 100) -> list[dict]:
    rows = _conn.execute(
        "SELECT * FROM leads ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def lead_exists(session_id: str) -> bool:
    row = _conn.execute(
        "SELECT 1 FROM leads WHERE session_id = ?", (session_id,)
    ).fetchone()
    return row is not None
