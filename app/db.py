"""Progress storage. One row per person per pattern, on a SQLite file."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .steps import Cursor

DB_PATH = Path(os.environ.get("ROWKEEPER_DB", "/data/rowkeeper.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS progress (
    user_email    TEXT NOT NULL,
    pattern_id    TEXT NOT NULL,
    section_index INTEGER NOT NULL DEFAULT 0,
    row           INTEGER NOT NULL DEFAULT 1,
    size          TEXT,
    step          INTEGER,
    step_row      INTEGER,
    repetition    INTEGER,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_email, pattern_id)
);
"""

#: Columns added after the first release, applied to existing databases.
#: The cursor columns are nullable on purpose: progress saved before they
#: existed has only a row number, and that is replayed into a cursor on read.
MIGRATIONS = [
    ("size", "ALTER TABLE progress ADD COLUMN size TEXT"),
    ("step", "ALTER TABLE progress ADD COLUMN step INTEGER"),
    ("step_row", "ALTER TABLE progress ADD COLUMN step_row INTEGER"),
    ("repetition", "ALTER TABLE progress ADD COLUMN repetition INTEGER"),
]


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(progress)")}
        for column, statement in MIGRATIONS:
            if column not in existing:
                conn.execute(statement)


@dataclass(frozen=True)
class Progress:
    section_index: int = 0
    row: int = 1
    size: str | None = None
    #: None for progress saved before cursors existed — replay `row` instead.
    cursor: Cursor | None = None


def _progress_from(record) -> Progress:
    cursor = None
    if record["step"] is not None:
        cursor = Cursor(record["step"], record["step_row"] or 0, record["repetition"] or 0)
    return Progress(record["section_index"], record["row"], record["size"], cursor)


COLUMNS = "section_index, row, size, step, step_row, repetition"


def get_progress(user_email: str, pattern_id: str) -> Progress:
    """Where this person is in this pattern. Defaults to the very start."""
    with connect() as conn:
        found = conn.execute(
            f"SELECT {COLUMNS} FROM progress WHERE user_email = ? AND pattern_id = ?",
            (user_email, pattern_id),
        ).fetchone()
    return _progress_from(found) if found else Progress()


def set_progress(
    user_email: str,
    pattern_id: str,
    section_index: int,
    row: int,
    size: str | None = None,
    cursor: Cursor | None = None,
) -> None:
    cursor = cursor or Cursor()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO progress (
                user_email, pattern_id, section_index, row, size,
                step, step_row, repetition, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT (user_email, pattern_id) DO UPDATE SET
                section_index = excluded.section_index,
                row           = excluded.row,
                size          = excluded.size,
                step          = excluded.step,
                step_row      = excluded.step_row,
                repetition    = excluded.repetition,
                updated_at    = excluded.updated_at
            """,
            (
                user_email, pattern_id, section_index, row, size,
                cursor.step, cursor.row_in_step, cursor.repetition,
            ),
        )


def all_progress(user_email: str) -> dict[str, Progress]:
    with connect() as conn:
        rows = conn.execute(
            f"SELECT pattern_id, {COLUMNS} FROM progress WHERE user_email = ?",
            (user_email,),
        ).fetchall()
    return {r["pattern_id"]: _progress_from(r) for r in rows}
