"""SQLite storage: one `reports` table shared by every source, plus run bookkeeping."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    report_id     TEXT PRIMARY KEY,          -- "<source>:<source_id>"
    source        TEXT NOT NULL,             -- "ntsb" | "asrs"
    source_id     TEXT NOT NULL,
    event_date    TEXT,                      -- ISO date, month precision allowed (YYYY-MM-01)
    aircraft      TEXT,
    narrative     TEXT NOT NULL,
    synopsis      TEXT,                      -- NTSB probable cause / ASRS analyst synopsis
    label         TEXT,                      -- ground-truth cause label (NTSB only)
    content_hash  TEXT NOT NULL,
    first_seen_run INTEGER NOT NULL,
    last_changed_run INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reports_source_date ON reports(source, event_date);
CREATE INDEX IF NOT EXISTS idx_reports_label ON reports(label);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    input_hash  TEXT NOT NULL,               -- hash of the input file(s); identical input is skipped
    started_at  TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    status      TEXT NOT NULL DEFAULT 'running',  -- running | done | skipped | failed
    rows_read   INTEGER DEFAULT 0,
    inserted    INTEGER DEFAULT 0,
    updated     INTEGER DEFAULT 0,
    unchanged   INTEGER DEFAULT 0,
    rejected    INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS rejects (
    run_id     INTEGER NOT NULL REFERENCES ingest_runs(run_id),
    source_id  TEXT,
    reason     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS predictions (
    report_id     TEXT NOT NULL REFERENCES reports(report_id),
    model_version TEXT NOT NULL,
    label         TEXT NOT NULL,
    confidence    REAL NOT NULL,
    uncertain     INTEGER NOT NULL,          -- 1 if confidence fell below the threshold
    PRIMARY KEY (report_id, model_version)
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn


def connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Read-only connection for the web server: it can never modify the data."""
    if not Path(db_path).exists():
        raise FileNotFoundError(f"Database {db_path} not found")
    conn = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn
