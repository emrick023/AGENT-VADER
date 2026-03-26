from __future__ import annotations

import json
from datetime import date

from app.ingestion.types import FreshnessResult, NormalizedIndicatorRecord
from app.ingestion.utils import utcnow_iso
from app.storage.db import SQLiteDB


class IngestionRepository:
    def __init__(self, db: SQLiteDB) -> None:
        self.db = db

    def create_run(
        self,
        *,
        run_id: str,
        job_name: str,
        status: str,
        started_at: str,
        notes: str | None = None,
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (run_id, job_name, status, started_at, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, job_name, status, started_at, notes),
            )
            conn.commit()

    def complete_run(self, *, run_id: str, status: str, completed_at: str) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET status = ?, completed_at = ?
                WHERE run_id = ?
                """,
                (status, completed_at, run_id),
            )
            conn.commit()

    def insert_indicator_value(self, *, run_id: str, record: NormalizedIndicatorRecord) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO indicator_values (
                    run_id,
                    indicator_name,
                    bucket_name,
                    value_raw,
                    value_normalized,
                    value_date,
                    source_name,
                    source_type,
                    source_priority,
                    used_fallback,
                    is_missing,
                    is_stale,
                    freshness_label,
                    notes,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    record.indicator_name,
                    record.bucket_name,
                    record.value_raw,
                    record.value_normalized,
                    record.value_date.isoformat() if record.value_date else None,
                    record.source_name,
                    record.source_type,
                    record.source_priority,
                    int(record.used_fallback),
                    int(record.is_missing),
                    int(record.is_stale),
                    record.freshness_label,
                    record.notes,
                    utcnow_iso(),
                ),
            )
            conn.commit()

    def upsert_data_freshness(
        self,
        *,
        run_id: str,
        indicator_name: str,
        cadence: str,
        threshold_days: int,
        as_of_date: date,
        freshness: FreshnessResult,
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO data_freshness (
                    indicator_name,
                    run_id,
                    freshness_label,
                    source_freshness,
                    dashboard_freshness,
                    age_days,
                    cadence,
                    threshold_days,
                    is_missing,
                    as_of_date,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(indicator_name) DO UPDATE SET
                    run_id=excluded.run_id,
                    freshness_label=excluded.freshness_label,
                    source_freshness=excluded.source_freshness,
                    dashboard_freshness=excluded.dashboard_freshness,
                    age_days=excluded.age_days,
                    cadence=excluded.cadence,
                    threshold_days=excluded.threshold_days,
                    is_missing=excluded.is_missing,
                    as_of_date=excluded.as_of_date,
                    updated_at=excluded.updated_at
                """,
                (
                    indicator_name,
                    run_id,
                    freshness.indicator_freshness,
                    freshness.source_freshness,
                    freshness.dashboard_freshness,
                    freshness.age_days,
                    cadence,
                    threshold_days,
                    int(freshness.is_missing),
                    as_of_date.isoformat(),
                    utcnow_iso(),
                ),
            )
            conn.commit()

    def insert_task_log(
        self,
        *,
        run_id: str,
        task_name: str,
        level: str,
        message: str,
        indicator_name: str | None = None,
        details: dict | None = None,
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO task_logs (
                    run_id,
                    task_name,
                    indicator_name,
                    level,
                    message,
                    details,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    task_name,
                    indicator_name,
                    level,
                    message,
                    json.dumps(details, sort_keys=True) if details else None,
                    utcnow_iso(),
                ),
            )
            conn.commit()

    def insert_system_alert(
        self,
        *,
        run_id: str,
        alert_type: str,
        severity: str,
        message: str,
        indicator_name: str | None = None,
        is_active: bool = True,
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO system_alerts (
                    run_id,
                    alert_type,
                    indicator_name,
                    severity,
                    message,
                    is_active,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    alert_type,
                    indicator_name,
                    severity,
                    message,
                    int(is_active),
                    utcnow_iso(),
                ),
            )
            conn.commit()

    def get_run(self, run_id: str) -> dict | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT run_id, job_name, status, started_at, completed_at, notes
                FROM runs
                WHERE run_id = ?
                """,
                (run_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_indicator_values_for_run(self, run_id: str) -> list[dict]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    id,
                    run_id,
                    indicator_name,
                    bucket_name,
                    value_raw,
                    value_normalized,
                    value_date,
                    source_name,
                    source_type,
                    source_priority,
                    used_fallback,
                    is_missing,
                    is_stale,
                    freshness_label,
                    notes,
                    created_at
                FROM indicator_values
                WHERE run_id = ?
                ORDER BY id ASC
                """,
                (run_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_previous_indicator_row(self, *, indicator_name: str, run_id: str) -> dict | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT
                    id,
                    indicator_name,
                    value_raw,
                    value_normalized,
                    value_date,
                    is_missing,
                    is_stale,
                    created_at
                FROM indicator_values
                WHERE indicator_name = ?
                  AND run_id != ?
                  AND is_missing = 0
                  AND value_raw IS NOT NULL
                ORDER BY id DESC
                LIMIT 1
                """,
                (indicator_name, run_id),
            ).fetchone()
        return dict(row) if row else None

    def count_fallback_usage_for_run(self, run_id: str) -> int:
        with self.db.connect() as conn:
            count = conn.execute(
                """
                SELECT COUNT(*)
                FROM indicator_values
                WHERE run_id = ? AND used_fallback = 1
                """,
                (run_id,),
            ).fetchone()[0]
        return int(count)

    def insert_run_output(self, *, run_id: str, output_type: str, payload: dict) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO run_outputs (run_id, output_type, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (run_id, output_type, json.dumps(payload, sort_keys=True), utcnow_iso()),
            )
            conn.commit()

    def get_latest_run_output(self, *, output_type: str) -> dict | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT
                    ro.id,
                    ro.run_id,
                    ro.output_type,
                    ro.payload_json,
                    ro.created_at AS output_created_at,
                    r.job_name,
                    r.status AS run_status,
                    r.started_at,
                    r.completed_at,
                    r.notes
                FROM run_outputs ro
                LEFT JOIN runs r ON r.run_id = ro.run_id
                WHERE ro.output_type = ?
                ORDER BY ro.id DESC
                LIMIT 1
                """,
                (output_type,),
            ).fetchone()

        if not row:
            return None

        payload = dict(row)
        raw_payload = payload.pop("payload_json")
        try:
            payload["payload"] = json.loads(raw_payload) if raw_payload else {}
        except json.JSONDecodeError:
            payload["payload"] = {}
        return payload

    def get_latest_run_by_job(self, *, job_name: str) -> dict | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT run_id, job_name, status, started_at, completed_at, notes
                FROM runs
                WHERE job_name = ?
                ORDER BY started_at DESC, run_id DESC
                LIMIT 1
                """,
                (job_name,),
            ).fetchone()
        return dict(row) if row else None

    def list_recent_runs(self, *, limit: int = 20) -> list[dict]:
        safe_limit = max(1, min(limit, 100))
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, job_name, status, started_at, completed_at, notes
                FROM runs
                ORDER BY started_at DESC, run_id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_active_alert_summary(self) -> dict:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT severity, COUNT(*) AS count
                FROM system_alerts
                WHERE is_active = 1
                GROUP BY severity
                """
            ).fetchall()

        by_severity = {"error": 0, "warning": 0, "info": 0}
        for row in rows:
            by_severity[row["severity"]] = int(row["count"])

        return {
            "total_active": int(sum(by_severity.values())),
            "by_severity": by_severity,
        }
