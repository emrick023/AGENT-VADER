from __future__ import annotations

import sqlite3
from pathlib import Path


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    job_name TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS indicator_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    indicator_name TEXT NOT NULL,
    bucket_name TEXT NOT NULL,
    value_raw REAL,
    value_normalized REAL,
    value_date TEXT,
    source_name TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_priority INTEGER NOT NULL,
    used_fallback INTEGER NOT NULL,
    is_missing INTEGER NOT NULL,
    is_stale INTEGER NOT NULL,
    freshness_label TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_freshness (
    indicator_name TEXT PRIMARY KEY,
    run_id TEXT,
    freshness_label TEXT NOT NULL,
    source_freshness TEXT NOT NULL,
    dashboard_freshness TEXT NOT NULL,
    age_days INTEGER,
    cadence TEXT NOT NULL,
    threshold_days INTEGER NOT NULL,
    is_missing INTEGER NOT NULL,
    as_of_date TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    task_name TEXT NOT NULL,
    indicator_name TEXT,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    details TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_outputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    output_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS system_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    alert_type TEXT NOT NULL,
    indicator_name TEXT,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    is_active INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""


class SQLiteDB:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        path = Path(self.db_path)
        if path.parent and str(path.parent) not in {"", "."}:
            path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def ensure_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
