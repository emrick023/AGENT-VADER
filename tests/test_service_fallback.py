import logging
import sqlite3
from datetime import date

from app.ingestion.service import IngestionService
from app.ingestion.types import FetchResult
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


class FailingFredClient:
    def fetch_indicator(self, definition):
        return FetchResult.failure(
            indicator_name=definition.indicator_name,
            source_name="fred",
            source_type="api",
            source_priority=1,
            error="forced fred failure",
        )


class ConfigurablePublisherClient:
    def __init__(self, *, should_succeed: bool) -> None:
        self.should_succeed = should_succeed

    def fetch_indicator(self, definition):
        if self.should_succeed:
            return FetchResult(
                indicator_name=definition.indicator_name,
                success=True,
                source_name=definition.fallback_source or "publisher",
                source_type="publisher",
                source_priority=2,
                value=4.0,
                value_date=date(2026, 3, 10),
            )
        return FetchResult.failure(
            indicator_name=definition.indicator_name,
            source_name=definition.fallback_source or "publisher",
            source_type="publisher",
            source_priority=2,
            error="forced publisher failure",
        )


def _build_service(db_path: str, *, publisher_success: bool) -> IngestionService:
    db = SQLiteDB(db_path)
    db.ensure_schema()
    repository = IngestionRepository(db)
    logger = logging.getLogger("test.ingestion")
    logger.setLevel(logging.INFO)
    return IngestionService(
        repository=repository,
        fred_client=FailingFredClient(),
        publisher_client=ConfigurablePublisherClient(should_succeed=publisher_success),
        logger=logger,
    )


def test_fallback_path_is_used(tmp_path) -> None:
    db_path = str(tmp_path / "fallback_success.db")
    service = _build_service(db_path, publisher_success=True)

    result = service.run_indicator("cpi", as_of_date=date(2026, 3, 24))

    assert result["fallback_used"] == 1
    assert result["missing"] == 0
    assert result["items"][0]["used_fallback"] is True
    assert result["items"][0]["source_name"] == "bls"


def test_missing_state_and_alert_when_all_sources_fail(tmp_path) -> None:
    db_path = str(tmp_path / "fallback_fail.db")
    service = _build_service(db_path, publisher_success=False)

    result = service.run_indicator("cpi", as_of_date=date(2026, 3, 24))

    assert result["missing"] == 1
    assert result["items"][0]["is_missing"] is True

    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM system_alerts WHERE alert_type = 'critical_data_missing'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert count == 1
