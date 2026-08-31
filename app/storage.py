"""Where things are written down.

At this step there is exactly one table: the raw transcript. That is the point - talking
produces notes, nothing else. Memories are a different shape, written by a different pass,
and they arrive in step 3.

SQLite is enough here and stays enough: this demo holds hundreds of rows, not millions.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

DB_PATH = Path(os.environ.get("EVELYNN_DB", "/srv/data/evelynn-lite.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- An episode is a moment, told: "we talked about X, it went like this".
-- It ages as a story does, and it is written once per consolidation pass.
CREATE TABLE IF NOT EXISTS episodes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    summary    TEXT NOT NULL,
    note_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

-- A fact is knowledge detached from the moment that produced it: "Arka builds agents".
-- It keeps a link to where it came from, so a memory can always be traced back.
-- `quote` is the evidence: the words from the transcript that produced this fact.
-- `grounded` says whether that quote was actually found there. A fact with no evidence
-- is kept, not dropped - but it is never mistaken for one that has some.
CREATE TABLE IF NOT EXISTS facts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    content    TEXT NOT NULL,
    episode_id INTEGER NOT NULL REFERENCES episodes(id),
    quote      TEXT NOT NULL DEFAULT '',
    grounded   INTEGER NOT NULL DEFAULT 0,
    -- The fact's vector, stored raw. NULL when no embedding model was available:
    -- recall then falls back to keywords instead of failing.
    embedding  BLOB,
    -- When the memory was switched off, or NULL while it is still live. Forgetting is
    -- not deleting: the row stays, so what the agent used to hold can still be audited
    -- and switched back on. A date rather than a flag, because "when" costs nothing to
    -- store and cannot be recovered later.
    forgotten_at TEXT,
    created_at TEXT NOT NULL
);

-- How far digestion has got. Without it, consolidating twice would either duplicate
-- everything or force re-reading the whole transcript every time.
CREATE TABLE IF NOT EXISTS cursor (
    id           INTEGER PRIMARY KEY CHECK (id = 1),
    last_note_id INTEGER NOT NULL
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
    return datetime.now(UTC).isoformat()


def connect() -> sqlite3.Connection:
    """Open the database, creating it on first use, then bring it up to date."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    _migrate(connection)
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    """Add columns a database created by an earlier version does not have.

    Additive only: nothing is dropped and nothing is rewritten, so an existing volume
    keeps its memories. Facts written before provenance existed default to ungrounded,
    which is the honest answer - no evidence was recorded for them.
    """
    existing = {row["name"] for row in connection.execute("PRAGMA table_info(facts)")}
    for column, definition in (
        ("quote", "TEXT NOT NULL DEFAULT ''"),
        ("grounded", "INTEGER NOT NULL DEFAULT 0"),
        ("embedding", "BLOB"),
        ("forgotten_at", "TEXT"),
    ):
        if column not in existing:
            connection.execute(f"ALTER TABLE facts ADD COLUMN {column} {definition}")
    connection.commit()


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
    """The transcript, oldest first - the order a conversation is read in."""
    rows = db().execute(
        "SELECT id, role, content, created_at FROM notes ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [Note(**dict(row)) for row in reversed(rows)]


def count_notes() -> int:
    return int(db().execute("SELECT COUNT(*) FROM notes").fetchone()[0])


def reset() -> None:
    """Wipe everything. Used by the tests, and by the 'start over' button."""
    for table in ("facts", "episodes", "notes", "cursor"):
        db().execute(f"DELETE FROM {table}")
    db().commit()


# ─── Memories ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Episode:
    id: int
    summary: str
    note_count: int
    created_at: str


@dataclass(frozen=True)
class Fact:
    id: int
    content: str
    episode_id: int
    #: The words from the transcript that produced this fact. Empty when the model gave none.
    quote: str
    #: Whether that quote was actually found in the transcript.
    grounded: bool
    created_at: str
    #: Raw vector bytes, or None when the fact was written without an embedding model.
    embedding: bytes | None = None
    #: When this memory was switched off, or None while it is still live.
    forgotten_at: str | None = None

    @property
    def forgotten(self) -> bool:
        return self.forgotten_at is not None


def digested_up_to() -> int:
    """Id of the last note already turned into memories. 0 means nothing yet."""
    row = db().execute("SELECT last_note_id FROM cursor WHERE id = 1").fetchone()
    return int(row["last_note_id"]) if row else 0


def undigested_notes() -> list[Note]:
    """Only what has not been consolidated yet.

    This is what makes a second pass cheap instead of duplicating work: we never
    re-read the whole transcript, only what arrived since last time.
    """
    rows = db().execute(
        "SELECT id, role, content, created_at FROM notes WHERE id > ? ORDER BY id",
        (digested_up_to(),),
    ).fetchall()
    return [Note(**dict(row)) for row in rows]


def save_memories(
    summary: str,
    facts: list[tuple[str, str, bool, bytes | None]],
    note_count: int,
    last_note_id: int,
) -> Episode:
    """Write one episode, its facts, and move the cursor - all or nothing.

    Wrapped in a single transaction: a crash halfway through must not leave facts
    pointing at an episode that was never written, nor a cursor claiming work that
    was not done.
    """
    created_at = _now()
    connection = db()
    try:
        cursor = connection.execute(
            "INSERT INTO episodes (summary, note_count, created_at) VALUES (?, ?, ?)",
            (summary, note_count, created_at),
        )
        episode_id = cursor.lastrowid
        for content, quote, grounded, embedding in facts:
            connection.execute(
                "INSERT INTO facts (content, episode_id, quote, grounded, created_at, embedding) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (content, episode_id, quote, int(grounded), created_at, embedding),
            )
        connection.execute(
            "INSERT INTO cursor (id, last_note_id) VALUES (1, ?) "
            "ON CONFLICT(id) DO UPDATE SET last_note_id = excluded.last_note_id",
            (last_note_id,),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return Episode(id=episode_id, summary=summary, note_count=note_count, created_at=created_at)


def all_episodes() -> list[Episode]:
    rows = db().execute(
        "SELECT id, summary, note_count, created_at FROM episodes ORDER BY id DESC"
    ).fetchall()
    return [Episode(**dict(row)) for row in rows]


_FACT_COLUMNS = "id, content, episode_id, quote, grounded, created_at, embedding, forgotten_at"


def _as_fact(row: sqlite3.Row) -> Fact:
    return Fact(**{**dict(row), "grounded": bool(row["grounded"])})


def all_facts() -> list[Fact]:
    """Everything ever learned, forgotten memories included.

    This is what the screen shows. A memory switched off must stay visible, or
    forgetting would be indistinguishable from data quietly disappearing.
    """
    rows = db().execute(f"SELECT {_FACT_COLUMNS} FROM facts ORDER BY id DESC").fetchall()
    return [_as_fact(row) for row in rows]


def active_facts() -> list[Fact]:
    """What the agent may still recall. This is what recall searches.

    The whole difference between the two functions above is which question they answer:
    *what does this system hold* versus *what may it still bring back*. Keeping them
    apart is what lets a memory be forgotten without being erased.
    """
    rows = db().execute(
        f"SELECT {_FACT_COLUMNS} FROM facts WHERE forgotten_at IS NULL ORDER BY id DESC"
    ).fetchall()
    return [_as_fact(row) for row in rows]


def set_forgotten(fact_id: int, forgotten: bool) -> Fact | None:
    """Switch one memory off, or back on. Returns None if there is no such memory.

    Idempotent: forgetting an already forgotten memory keeps the original date rather
    than refreshing it, so the record of *when* it was switched off survives a double
    click on the button.
    """
    row = db().execute(
        f"SELECT {_FACT_COLUMNS} FROM facts WHERE id = ?", (fact_id,)
    ).fetchone()
    if row is None:
        return None

    fact = _as_fact(row)
    if forgotten == fact.forgotten:
        return fact

    stamp = _now() if forgotten else None
    db().execute("UPDATE facts SET forgotten_at = ? WHERE id = ?", (stamp, fact_id))
    db().commit()
    return replace(fact, forgotten_at=stamp)
