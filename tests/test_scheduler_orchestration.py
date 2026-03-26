from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timedelta, timezone

from app.models.scoring_models import EventInput
from app.orchestration.scheduler import SchedulerOrchestrator
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


class _FakeIngestionService:
    def __init__(self, run_id: str = "ingestion-run-1") -> None:
        self.run_id = run_id
        self.call_count = 0

    def run_all(self) -> dict:
        self.call_count += 1
        return {"run_id": self.run_id}


class _FakeScoreResult:
    def __init__(self, run_id: str = "analysis-run-1") -> None:
        self.run_id = run_id
        self.final_bias = "hawkish"
        self.confidence_score = 78


class _FakeScoringEngine:
    def __init__(self) -> None:
        self.last_source_run_id: str | None = None
        self.last_events: list[EventInput] = []
        self.call_count = 0

    def analyze_run(
        self,
        *,
        source_run_id: str,
        events: list[EventInput] | None = None,
    ):
        self.call_count += 1
        self.last_source_run_id = source_run_id
        self.last_events = list(events or [])
        return _FakeScoreResult()


class _ExplodingIngestionService:
    def run_all(self) -> dict:
        raise RuntimeError("ingestion failed")


class _FakeEventScanService:
    def __init__(
        self,
        *,
        payload: dict | None = None,
        latest_events: list[EventInput] | None = None,
    ) -> None:
        self.payload = payload or {
            "status": "completed",
            "message": "Event scan completed.",
            "scanned_at": "2026-03-24T00:00:00+00:00",
            "events_scanned": 0,
            "high_impact_count": 0,
            "high_impact_events": [],
            "sources": [],
        }
        self.latest_events = latest_events or []
        self.run_scan_call_count = 0

    def run_scan(self, *, now: datetime | None = None) -> dict:
        self.run_scan_call_count += 1
        return self.payload

    def load_latest_events_for_analysis(
        self,
        *,
        now: datetime | None = None,
    ) -> list[EventInput]:
        return list(self.latest_events)


def _build_repository(db_path: str) -> IngestionRepository:
    db = SQLiteDB(db_path)
    db.ensure_schema()
    return IngestionRepository(db)


def _insert_run(
    repository: IngestionRepository,
    *,
    run_id: str,
    job_name: str,
    started_at: str,
) -> None:
    repository.create_run(
        run_id=run_id,
        job_name=job_name,
        status="completed",
        started_at=started_at,
        notes="test",
    )
    repository.complete_run(
        run_id=run_id,
        status="completed",
        completed_at=started_at,
    )


def test_scheduler_runs_macro_when_due(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_due.db")
    repository = _build_repository(db_path)
    ingestion = _FakeIngestionService(run_id="ingestion-due")
    scoring = _FakeScoringEngine()
    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=ingestion,
        scoring_engine=scoring,
        event_scan_service=_FakeEventScanService(),
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.due"),
    )

    result = orchestrator.run_cycle()

    assert result["macro"]["executed"] is True
    assert result["macro"]["ingestion_run_id"] == "ingestion-due"
    assert ingestion.call_count == 1
    assert scoring.call_count == 1
    assert scoring.last_source_run_id == "ingestion-due"
    assert result["macro"]["event_input_count"] == 0


def test_scheduler_skips_macro_when_not_due(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_not_due.db")
    repository = _build_repository(db_path)
    now = datetime.now(timezone.utc)
    _insert_run(
        repository,
        run_id="analysis-latest",
        job_name="analysis_scoring",
        started_at=(now - timedelta(minutes=10)).isoformat(timespec="seconds"),
    )

    ingestion = _FakeIngestionService()
    scoring = _FakeScoringEngine()
    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=ingestion,
        scoring_engine=scoring,
        event_scan_service=_FakeEventScanService(),
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.not_due"),
    )

    result = orchestrator.run_cycle()

    assert result["macro"]["executed"] is False
    assert result["macro"]["reason"] == "cadence_not_due"
    assert result["macro"]["minutes_until_due"] > 0
    assert ingestion.call_count == 0
    assert scoring.call_count == 0


def test_scheduler_skips_macro_when_previous_run_is_still_running(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_running.db")
    repository = _build_repository(db_path)
    repository.create_run(
        run_id="analysis-running",
        job_name="analysis_scoring",
        status="running",
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        notes="test",
    )

    ingestion = _FakeIngestionService()
    scoring = _FakeScoringEngine()
    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=ingestion,
        scoring_engine=scoring,
        event_scan_service=_FakeEventScanService(),
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.running"),
    )

    result = orchestrator.run_cycle()

    assert result["macro"]["executed"] is False
    assert result["macro"]["reason"] == "previous_run_in_progress"
    assert result["macro"]["active_run_id"] == "analysis-running"
    assert ingestion.call_count == 0
    assert scoring.call_count == 0


def test_scheduler_runs_event_scan_and_persists_payload(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_event_scan.db")
    repository = _build_repository(db_path)
    event_payload = {
        "status": "completed",
        "message": "Event scan completed.",
        "scanned_at": "2026-03-24T01:00:00+00:00",
        "events_scanned": 3,
        "high_impact_count": 1,
        "high_impact_events": [
            {
                "category": "oil_supply_disruption",
                "severity": "moderate",
                "direction": "hawkish",
                "dominant_channel": "oil_inflation",
            }
        ],
        "sources": [{"source_name": "wire", "error": None}],
    }
    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=_FakeIngestionService(),
        scoring_engine=_FakeScoringEngine(),
        event_scan_service=_FakeEventScanService(payload=event_payload),
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.event_scan"),
    )

    result = orchestrator.run_cycle()

    assert result["event_scan"]["executed"] is True
    latest = repository.get_latest_run_output(output_type="event_scan_payload")
    assert latest is not None
    assert latest["payload"]["status"] == "completed"
    assert latest["payload"]["high_impact_count"] == 1


def test_scheduler_skips_event_scan_when_not_due(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_event_not_due.db")
    repository = _build_repository(db_path)
    now = datetime.now(timezone.utc)
    _insert_run(
        repository,
        run_id="event-scan-latest",
        job_name="event_scan",
        started_at=(now - timedelta(minutes=5)).isoformat(timespec="seconds"),
    )

    event_scan_service = _FakeEventScanService()
    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=_FakeIngestionService(),
        scoring_engine=_FakeScoringEngine(),
        event_scan_service=event_scan_service,
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.event_not_due"),
    )

    result = orchestrator.run_cycle()

    assert result["event_scan"]["executed"] is False
    assert result["event_scan"]["reason"] == "cadence_not_due"
    assert result["event_scan"]["minutes_until_due"] > 0
    assert event_scan_service.run_scan_call_count == 0

    conn = sqlite3.connect(db_path)
    try:
        event_runs = conn.execute("SELECT COUNT(*) FROM runs WHERE job_name='event_scan'").fetchone()[0]
    finally:
        conn.close()
    assert event_runs == 1


def test_scheduler_returns_error_payload_and_continues_other_step(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_error.db")
    repository = _build_repository(db_path)
    now = datetime.now(timezone.utc)
    _insert_run(
        repository,
        run_id="event-old",
        job_name="event_scan",
        started_at=(now - timedelta(minutes=60)).isoformat(timespec="seconds"),
    )

    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=_ExplodingIngestionService(),
        scoring_engine=_FakeScoringEngine(),
        event_scan_service=_FakeEventScanService(),
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.error"),
    )

    result = orchestrator.run_cycle()

    assert result["macro"]["executed"] is False
    assert result["macro"]["reason"] == "execution_error"
    assert "ingestion failed" in result["macro"]["error"]
    assert result["event_scan"]["executed"] is True


def test_scheduler_passes_latest_scanned_events_to_macro_analysis(tmp_path) -> None:
    db_path = str(tmp_path / "scheduler_events_to_macro.db")
    repository = _build_repository(db_path)
    scoring = _FakeScoringEngine()
    event_scan_service = _FakeEventScanService(
        latest_events=[EventInput(category="oil_supply_disruption", severity="minor")]
    )

    orchestrator = SchedulerOrchestrator(
        repository=repository,
        ingestion_service=_FakeIngestionService(run_id="ingestion-with-events"),
        scoring_engine=scoring,
        event_scan_service=event_scan_service,
        macro_cadence_minutes=240,
        event_scan_cadence_minutes=30,
        logger=logging.getLogger("test.scheduler.events_to_macro"),
    )

    result = orchestrator.run_cycle()

    assert result["macro"]["executed"] is True
    assert result["macro"]["event_input_count"] == 1
    assert scoring.last_events[0].category == "oil_supply_disruption"
