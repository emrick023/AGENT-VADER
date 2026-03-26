from __future__ import annotations

from app.main import (
    operator_latest_event_scan,
    operator_latest_macro,
    operator_policy,
    operator_recent_runs,
    operator_status,
)
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


def _build_repository(db_path: str) -> IngestionRepository:
    db = SQLiteDB(db_path)
    db.ensure_schema()
    return IngestionRepository(db)


def _create_completed_run(
    repository: IngestionRepository,
    *,
    run_id: str,
    job_name: str,
    started_at: str,
    completed_at: str,
    status: str = "completed",
    notes: str | None = None,
) -> None:
    repository.create_run(
        run_id=run_id,
        job_name=job_name,
        status="running",
        started_at=started_at,
        notes=notes,
    )
    repository.complete_run(
        run_id=run_id,
        status=status,
        completed_at=completed_at,
    )


def test_operator_latest_macro_returns_latest_dashboard_payload(monkeypatch, tmp_path) -> None:
    db_path = str(tmp_path / "operator_macro.db")
    repository = _build_repository(db_path)
    _create_completed_run(
        repository,
        run_id="analysis-1",
        job_name="analysis_scoring",
        started_at="2026-03-24T00:10:00+00:00",
        completed_at="2026-03-24T00:11:00+00:00",
    )
    repository.insert_run_output(
        run_id="analysis-1",
        output_type="dashboard_payload",
        payload={"final_bias": "hawkish", "confidence_score": 84},
    )

    monkeypatch.setenv("AGENT_VADER_DB_PATH", db_path)
    response = operator_latest_macro()

    assert response["ok"] is True
    assert response["data"]["available"] is True
    assert response["data"]["output_type"] == "dashboard_payload"
    assert response["data"]["run"]["run_id"] == "analysis-1"
    assert response["data"]["output"]["payload"]["final_bias"] == "hawkish"


def test_operator_latest_event_scan_returns_unavailable_when_missing(monkeypatch, tmp_path) -> None:
    db_path = str(tmp_path / "operator_event_missing.db")
    _build_repository(db_path)

    monkeypatch.setenv("AGENT_VADER_DB_PATH", db_path)
    response = operator_latest_event_scan()

    assert response["ok"] is True
    assert response["data"]["available"] is False
    assert response["data"]["output_type"] == "event_scan_payload"
    assert "No event-scan payload is available yet." in response["message"]


def test_operator_status_marks_degraded_on_errors(monkeypatch, tmp_path) -> None:
    db_path = str(tmp_path / "operator_status.db")
    repository = _build_repository(db_path)
    _create_completed_run(
        repository,
        run_id="ingestion-1",
        job_name="ingestion",
        started_at="2026-03-24T00:00:00+00:00",
        completed_at="2026-03-24T00:01:00+00:00",
        status="completed_with_errors",
    )
    _create_completed_run(
        repository,
        run_id="analysis-1",
        job_name="analysis_scoring",
        started_at="2026-03-24T00:10:00+00:00",
        completed_at="2026-03-24T00:11:00+00:00",
    )
    repository.insert_system_alert(
        run_id="ingestion-1",
        alert_type="critical_data_missing",
        severity="error",
        message="Mandatory input missing",
        is_active=True,
    )

    monkeypatch.setenv("AGENT_VADER_DB_PATH", db_path)
    response = operator_status()

    assert response["ok"] is True
    assert response["data"]["system_state"] == "degraded"
    assert response["data"]["ingestion"]["status"] == "completed_with_errors"
    assert response["data"]["alerts"]["total_active"] == 1
    assert response["data"]["alerts"]["by_severity"]["error"] == 1


def test_operator_recent_runs_honors_limit_and_order(monkeypatch, tmp_path) -> None:
    db_path = str(tmp_path / "operator_recent.db")
    repository = _build_repository(db_path)
    _create_completed_run(
        repository,
        run_id="run-1",
        job_name="ingestion",
        started_at="2026-03-24T00:00:00+00:00",
        completed_at="2026-03-24T00:01:00+00:00",
    )
    _create_completed_run(
        repository,
        run_id="run-2",
        job_name="analysis_scoring",
        started_at="2026-03-24T00:10:00+00:00",
        completed_at="2026-03-24T00:11:00+00:00",
    )
    _create_completed_run(
        repository,
        run_id="run-3",
        job_name="event_scan",
        started_at="2026-03-24T00:20:00+00:00",
        completed_at="2026-03-24T00:21:00+00:00",
    )

    monkeypatch.setenv("AGENT_VADER_DB_PATH", db_path)
    response = operator_recent_runs(limit=2)

    assert response["ok"] is True
    assert response["data"]["count"] == 2
    assert response["data"]["limit"] == 2
    assert response["data"]["items"][0]["run_id"] == "run-3"
    assert response["data"]["items"][1]["run_id"] == "run-2"


def test_operator_policy_returns_locked_rules(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_VADER_MACRO_CADENCE_MINUTES", "240")
    monkeypatch.setenv("AGENT_VADER_EVENT_SCAN_CADENCE_MINUTES", "30")
    monkeypatch.setenv("AGENT_VADER_LOW_NOISE_MIN_CONFIDENCE", "70")
    monkeypatch.setenv("AGENT_VADER_RETENTION_WINDOW_DAYS", "30")

    response = operator_policy()

    assert response["ok"] is True
    assert response["data"]["cadence"]["macro_analysis_minutes"] == 240
    assert response["data"]["cadence"]["event_scan_minutes"] == 30
    assert response["data"]["low_noise"]["publish_min_confidence"] == 70
    assert response["data"]["retention_window_days"] == 30
    assert "system_state" in response["data"]["mandatory_status_indicators"]
    assert len(response["data"]["high_impact_event_criteria"]) >= 1
