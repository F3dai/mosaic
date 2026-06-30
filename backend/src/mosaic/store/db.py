"""SQLite schema + connection for Mosaic's derived data."""

from __future__ import annotations

import sqlite3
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
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
