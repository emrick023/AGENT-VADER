import sqlite3
from datetime import date

from app.ingestion.types import NormalizedIndicatorRecord
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


def test_indicator_value_insert_path(tmp_path) -> None:
    db_path = str(tmp_path / "storage.db")
    db = SQLiteDB(db_path)
    db.ensure_schema()
    repository = IngestionRepository(db)

    repository.create_run(
        run_id="run-1",
        job_name="ingestion",
        status="running",
        started_at="2026-03-24T00:00:00+00:00",
    )
    repository.insert_indicator_value(
        run_id="run-1",
        record=NormalizedIndicatorRecord(
            indicator_name="cpi",
            bucket_name="inflation",
            value_raw=315.2,
            value_normalized=315.2,
            value_date=date(2026, 3, 1),
            source_name="fred",
            source_type="api",
            source_priority=1,
            used_fallback=False,
            is_missing=False,
            is_stale=False,
            freshness_label="fresh",
            notes="test insert",
        ),
    )

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT indicator_name, value_raw, source_name FROM indicator_values"
        ).fetchone()
    finally:
        conn.close()

    assert row[0] == "cpi"
    assert row[1] == 315.2
    assert row[2] == "fred"
