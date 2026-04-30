from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional


DB_PATH = Path(__file__).with_name("vocab.db")

ALLOWED_STATUSES = {"unknown", "learning", "mastered"}


@dataclass(frozen=True)
class VocabEntry:
    id: int
    text: str
    translation: str
    sentence: str
    created_at: str
    status: str


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _fingerprint(text: str, sentence: str) -> str:
    raw = (text.strip().lower() + "\n" + (sentence or "").strip()).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vocab_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            translation TEXT NOT NULL,
            sentence TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            fingerprint TEXT NOT NULL UNIQUE
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_vocab_status ON vocab_entries(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_vocab_created ON vocab_entries(created_at)")
    conn.commit()


def add_entry(
    conn: sqlite3.Connection,
    *,
    text: str,
    translation: str,
    sentence: str = "",
    status: str = "unknown",
) -> Optional[int]:
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status: {status}")

    fp = _fingerprint(text, sentence)
    try:
        cur = conn.execute(
            """
            INSERT INTO vocab_entries (text, translation, sentence, created_at, status, fingerprint)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (text.strip(), translation.strip(), (sentence or "").strip(), _utc_iso(), status, fp),
        )
        conn.commit()
        return int(cur.lastrowid)
    except sqlite3.IntegrityError:
        return None


def list_entries(
    conn: sqlite3.Connection,
    *,
    status: Optional[str] = None,
    limit: int = 500,
) -> list[VocabEntry]:
    params: list[object] = []
    where = ""
    if status:
        where = "WHERE status = ?"
        params.append(status)
    params.append(int(limit))

    rows = conn.execute(
        f"""
        SELECT id, text, translation, sentence, created_at, status
        FROM vocab_entries
        {where}
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [VocabEntry(**dict(r)) for r in rows]


def update_status(conn: sqlite3.Connection, entry_id: int, status: str) -> bool:
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status: {status}")
    cur = conn.execute(
        "UPDATE vocab_entries SET status = ? WHERE id = ?",
        (status, int(entry_id)),
    )
    conn.commit()
    return cur.rowcount > 0


def get_by_id(conn: sqlite3.Connection, entry_id: int) -> Optional[VocabEntry]:
    row = conn.execute(
        "SELECT id, text, translation, sentence, created_at, status FROM vocab_entries WHERE id = ?",
        (int(entry_id),),
    ).fetchone()
    return VocabEntry(**dict(row)) if row else None
