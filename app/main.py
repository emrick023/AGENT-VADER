from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from app.config.settings import get_settings
from app.ingestion.registry import list_indicator_definitions
from app.ingestion.service import build_ingestion_service
from app.ingestion.utils import utcnow_iso
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


app = FastAPI(title="Agent Vader API", version="0.3.0")

MANDATORY_STATUS_INDICATORS = (
    "system_state",
    "latest_ingestion_status",
    "latest_analysis_status",
    "active_alert_count",
)

HIGH_IMPACT_EVENT_CRITERIA = (
    "direct expected impact on inflation trend",
    "direct expected impact on labor-market stress",
    "direct expected impact on growth momentum",
    "financial-stability shock with policy spillover risk",
    "energy or commodities supply shock with broad price pass-through",
)


def _build_repository() -> IngestionRepository:
    settings = get_settings()
    db = SQLiteDB(settings.db_path)
    db.ensure_schema()
    return IngestionRepository(db)


def _ok_response(*, data: dict, message: str | None = None) -> dict:
    response = {
        "ok": True,
        "timestamp": utcnow_iso(),
        "data": data,
    }
    if message:
        response["message"] = message
    return response


def _run_snapshot(run_row: dict | None) -> dict:
    if not run_row:
        return {
            "available": False,
            "run_id": None,
            "job_name": None,
            "status": None,
            "started_at": None,
            "completed_at": None,
            "notes": None,
        }
    return {
        "available": True,
        "run_id": run_row["run_id"],
        "job_name": run_row["job_name"],
        "status": run_row["status"],
        "started_at": run_row["started_at"],
        "completed_at": run_row["completed_at"],
        "notes": run_row["notes"],
    }


def _latest_output_response(
    *,
    output_row: dict | None,
    output_type: str,
    unavailable_message: str,
) -> dict:
    if not output_row:
        return _ok_response(
            data={
                "available": False,
                "output_type": output_type,
                "run": None,
                "output": None,
            },
            message=unavailable_message,
        )

    return _ok_response(
        data={
            "available": True,
            "output_type": output_type,
            "run": {
                "run_id": output_row["run_id"],
                "job_name": output_row["job_name"],
                "status": output_row["run_status"],
                "started_at": output_row["started_at"],
                "completed_at": output_row["completed_at"],
                "notes": output_row["notes"],
            },
            "output": {
                "created_at": output_row["output_created_at"],
                "payload": output_row["payload"],
            },
        }
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/debug/ingestion/registry")
def debug_ingestion_registry() -> list[dict]:
    return [item.to_dict() for item in list_indicator_definitions()]


@app.post("/debug/ingestion/run")
def debug_run_ingestion(
    indicator: Optional[str] = Query(default=None),
    bucket: Optional[str] = Query(default=None),
    as_of_date: Optional[str] = Query(default=None),
) -> dict:
    if indicator and bucket:
        raise HTTPException(status_code=400, detail="Use indicator or bucket, not both")

    try:
        parsed_as_of = date.fromisoformat(as_of_date) if as_of_date else None
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid as_of_date format. Use YYYY-MM-DD.",
        ) from exc

    service = build_ingestion_service()

    try:
        if indicator:
            return service.run_indicator(indicator, as_of_date=parsed_as_of)
        if bucket:
            return service.run_bucket(bucket, as_of_date=parsed_as_of)
        return service.run_all(as_of_date=parsed_as_of)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/operator/latest/macro")
def operator_latest_macro() -> dict:
    repository = _build_repository()
    output_row = repository.get_latest_run_output(output_type="dashboard_payload")
    return _latest_output_response(
        output_row=output_row,
        output_type="dashboard_payload",
        unavailable_message="No macro dashboard payload is available yet.",
    )


@app.get("/operator/latest/event-scan")
def operator_latest_event_scan() -> dict:
    repository = _build_repository()
    output_row = repository.get_latest_run_output(output_type="event_scan_payload")
    return _latest_output_response(
        output_row=output_row,
        output_type="event_scan_payload",
        unavailable_message="No event-scan payload is available yet.",
    )


@app.get("/operator/status")
def operator_status() -> dict:
    repository = _build_repository()
    latest_ingestion = repository.get_latest_run_by_job(job_name="ingestion")
    latest_analysis = repository.get_latest_run_by_job(job_name="analysis_scoring")
    alert_summary = repository.get_active_alert_summary()

    has_run_errors = any(
        run and run["status"] in {"failed", "completed_with_errors"}
        for run in [latest_ingestion, latest_analysis]
    )
    has_error_alert = alert_summary["by_severity"].get("error", 0) > 0

    if not latest_ingestion and not latest_analysis:
        system_state = "unavailable"
    elif has_run_errors or has_error_alert:
        system_state = "degraded"
    else:
        system_state = "ok"

    return _ok_response(
        data={
            "system_state": system_state,
            "ingestion": _run_snapshot(latest_ingestion),
            "analysis": _run_snapshot(latest_analysis),
            "alerts": alert_summary,
        }
    )


@app.get("/operator/runs/recent")
def operator_recent_runs(
    limit: int = Query(default=20, ge=1, le=100),
) -> dict:
    repository = _build_repository()
    runs = repository.list_recent_runs(limit=limit)
    return _ok_response(
        data={
            "count": len(runs),
            "limit": limit,
            "items": runs,
        }
    )


@app.get("/operator/policy")
def operator_policy() -> dict:
    settings = get_settings()
    return _ok_response(
        data={
            "cadence": {
                "macro_analysis_minutes": settings.macro_analysis_cadence_minutes,
                "event_scan_minutes": settings.event_scan_cadence_minutes,
            },
            "high_impact_event_criteria": list(HIGH_IMPACT_EVENT_CRITERIA),
            "low_noise": {
                "publish_min_confidence": settings.low_noise_min_confidence,
            },
            "mandatory_status_indicators": list(MANDATORY_STATUS_INDICATORS),
            "retention_window_days": settings.retention_window_days,
        }
    )
