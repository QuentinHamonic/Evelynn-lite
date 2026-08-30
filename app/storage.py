"""Where things are written down.

At this step there is exactly one table: the raw transcript. That is the point — talking
produces notes, nothing else. Memories are a different shape, written by a different pass,
and they arrive in step 3.

SQLite is enough here and stays enough: this demo holds hundreds of rows, not millions.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("EVELYNN_DB", "/srv/data/evelynn-lite.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Note:
    """One line of the transcript. Faithful and dumb, on purpose."""

    id: int
    role: str
    content: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    """Open the database, creating it on first use."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


_conn: sqlite3.Connection | None = None


def db() -> sqlite3.Connection:
    """One shared connection. Single process, single user, no pool needed."""
    global _conn
    if _conn is None:
        _conn = connect()
    return _conn


def write_note(role: str, content: str) -> Note:
    """Record one line of the conversation. No analysis, no extraction, no judgement."""
    created_at = _now()
    cursor = db().execute(
        "INSERT INTO notes (role, content, created_at) VALUES (?, ?, ?)",
        (role, content, created_at),
    )
    db().commit()
    return Note(id=cursor.lastrowid, role=role, content=content, created_at=created_at)


def recent_notes(limit: int = 50) -> list[Note]:
    """The transcript, oldest first — the order a conversation is read in."""
    rows = db().execute(
        "SELECT id, role, content, created_at FROM notes ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [Note(**dict(row)) for row in reversed(rows)]


def count_notes() -> int:
    return int(db().execute("SELECT COUNT(*) FROM notes").fetchone()[0])


def reset() -> None:
    """Wipe everything. Used by the tests, and by the 'start over' button later."""
    db().execute("DELETE FROM notes")
    db().commit()
