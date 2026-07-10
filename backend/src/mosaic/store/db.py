"""SQLite schema + connection for Mosaic's derived data."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    horizon TEXT NOT NULL DEFAULT 'day',
    provider TEXT,
    model TEXT,
    created_at TEXT,
    day_context_json TEXT,
    redaction_audit_json TEXT,
    output_json TEXT,
    edited INTEGER DEFAULT 0,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_usd REAL,
    UNIQUE(date, horizon)
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    provider TEXT,
    model TEXT,
    prompt TEXT,
    response TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    latency_ms INTEGER,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS metric_defs (
    id TEXT PRIMARY KEY,
    type TEXT,
    prompt TEXT,
    min REAL,
    max REAL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS automation_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_key TEXT NOT NULL,        -- normalized workflow_name, used to match recurrence
    workflow_name TEXT NOT NULL,
    first_seen TEXT NOT NULL,          -- date (YYYY-MM-DD) first observed
    last_seen TEXT NOT NULL,           -- date (YYYY-MM-DD) most recently observed
    days_seen INTEGER NOT NULL DEFAULT 1,
    latest_json TEXT NOT NULL,         -- most recent full AutomationCandidate payload
    status TEXT NOT NULL DEFAULT 'new',  -- new | accepted | built | dismissed
    built_path TEXT,                   -- where `mosaic automate build` wrote the script
    UNIQUE(workflow_key)
);

-- One line of stated intent per day: what the user says they want to get done.
-- The coach evaluates the day against these instead of just narrating it.
CREATE TABLE IF NOT EXISTS day_plans (
    date TEXT PRIMARY KEY,             -- YYYY-MM-DD (local)
    priorities TEXT NOT NULL,          -- JSON list of strings
    note TEXT,
    created_at TEXT,
    updated_at TEXT
);

-- The ONE concrete recommendation each coaching run commits to. The next run
-- evaluates whether it was followed — this is the accountability loop.
CREATE TABLE IF NOT EXISTS commitments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL UNIQUE,         -- day the recommendation was issued (applies to the next day)
    recommendation TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | kept | partial | missed | unclear
    evaluation_note TEXT,
    evaluated_on TEXT                  -- date of the run that judged it
);

-- One numeric summary row per day. Closed (past) days are computed once and marked
-- finalized; today's row is recomputed live. Powers stats / goals / heatmap / trends
-- as single SQL reads instead of re-aggregating raw events on every request.
CREATE TABLE IF NOT EXISTS day_summaries (
    date TEXT PRIMARY KEY,             -- YYYY-MM-DD (local)
    total_minutes REAL NOT NULL DEFAULT 0,
    category_minutes TEXT NOT NULL DEFAULT '{}',   -- JSON {category: minutes}
    session_count INTEGER NOT NULL DEFAULT 0,
    longest_session_minutes REAL NOT NULL DEFAULT 0,
    first_activity TEXT,              -- ISO local time of first block
    last_activity TEXT,               -- ISO local time of last block
    claude_code_minutes REAL NOT NULL DEFAULT 0,
    claude_session_count INTEGER NOT NULL DEFAULT 0,
    taxonomy_version INTEGER NOT NULL DEFAULT 0,
    finalized INTEGER NOT NULL DEFAULT 0,           -- 1 = immutable closed day
    computed_at TEXT
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


# Columns added after a table first shipped. CREATE IF NOT EXISTS won't add them
# to existing databases, so init_db applies these as idempotent ALTERs.
_MIGRATIONS: dict[str, dict[str, str]] = {
    "automation_candidates": {
        "status": "TEXT NOT NULL DEFAULT 'new'",
        "built_path": "TEXT",
    },
    "day_summaries": {
        "focus_score": "INTEGER",
    },
}


def init_db(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        for table, columns in _MIGRATIONS.items():
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            for col, decl in columns.items():
                if col not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        conn.commit()
    finally:
        conn.close()


# Paths already run through init_db this process — schema init is idempotent but
# not free, so open_db pays it once per database instead of once per query.
_initialized: set[str] = set()


@contextmanager
def open_db(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Yield a connection to an initialized database, closing it afterwards."""
    key = str(db_path)
    if key not in _initialized:
        init_db(db_path)
        _initialized.add(key)
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()
