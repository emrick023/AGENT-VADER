from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from app.analysis.scoring_engine import build_scoring_engine
from app.config.settings import Settings, get_settings
from app.event_scan.service import build_event_scan_service
from app.ingestion.service import build_ingestion_service
from app.ingestion.utils import utcnow_iso
from app.models.scoring_models import EventInput
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


class _ScoreResultLike(Protocol):
    run_id: str
    final_bias: str
    confidence_score: int


class _IngestionServiceLike(Protocol):
    def run_all(self) -> dict: ...


class _ScoringEngineLike(Protocol):
    def analyze_run(
        self,
        *,
        source_run_id: str,
        events: list[EventInput] | None = None,
    ) -> _ScoreResultLike: ...


class _EventScanServiceLike(Protocol):
    def run_scan(self, *, now: datetime | None = None) -> dict: ...

    def load_latest_events_for_analysis(
        self,
        *,
        now: datetime | None = None,
    ) -> list[EventInput]: ...


@dataclass
class _ScheduleDecision:
    due: bool
    minutes_since_last_run: int | None
    minutes_until_due: int


class SchedulerOrchestrator:
    def __init__(
        self,
        *,
        repository: IngestionRepository,
        ingestion_service: _IngestionServiceLike,
        scoring_engine: _ScoringEngineLike,
        event_scan_service: _EventScanServiceLike,
        macro_cadence_minutes: int,
        event_scan_cadence_minutes: int,
        logger: logging.Logger,
    ) -> None:
        self.repository = repository
        self.ingestion_service = ingestion_service
        self.scoring_engine = scoring_engine
        self.event_scan_service = event_scan_service
        self.macro_cadence_minutes = max(1, macro_cadence_minutes)
        self.event_scan_cadence_minutes = max(1, event_scan_cadence_minutes)
        self.logger = logger

    def run_cycle(self) -> dict:
        now = datetime.now(timezone.utc)
        macro = self._safe_cycle_step(step_name="macro", runner=self._run_macro_if_due, now=now)
        event_scan = self._safe_cycle_step(
            step_name="event_scan",
            runner=self._run_event_scan_if_due,
            now=now,
        )
        return {
            "timestamp": utcnow_iso(),
            "macro": macro,
            "event_scan": event_scan,
        }

    def _safe_cycle_step(self, *, step_name: str, runner, now: datetime) -> dict:
        try:
            return runner(now)
        except Exception as exc:  # pragma: no cover - defensive path
            self.logger.exception("scheduler: %s step failed", step_name)
            return {
                "scheduled": True,
                "executed": False,
                "reason": "execution_error",
                "error": str(exc),
            }

    def _run_macro_if_due(self, now: datetime) -> dict:
        latest = self.repository.get_latest_run_by_job(job_name="analysis_scoring")
        if latest and latest.get("status") == "running":
            return {
                "scheduled": True,
                "executed": False,
                "reason": "previous_run_in_progress",
                "cadence_minutes": self.macro_cadence_minutes,
                "active_run_id": latest.get("run_id"),
            }

        decision = self._due_decision(
            latest_run=latest,
            cadence_minutes=self.macro_cadence_minutes,
            now=now,
        )
        if not decision.due:
            return {
                "scheduled": True,
                "executed": False,
                "reason": "cadence_not_due",
                "cadence_minutes": self.macro_cadence_minutes,
                "minutes_since_last_run": decision.minutes_since_last_run,
                "minutes_until_due": decision.minutes_until_due,
            }

        self.logger.info("scheduler: running macro cycle")
        ingestion_result = self.ingestion_service.run_all()
        source_run_id = ingestion_result["run_id"]
        event_inputs = self.event_scan_service.load_latest_events_for_analysis(now=now)
        scoring_result = self.scoring_engine.analyze_run(
            source_run_id=source_run_id,
            events=event_inputs,
        )
        return {
            "scheduled": True,
            "executed": True,
            "cadence_minutes": self.macro_cadence_minutes,
            "ingestion_run_id": source_run_id,
            "analysis_run_id": scoring_result.run_id,
            "analysis_final_bias": scoring_result.final_bias,
            "analysis_confidence_score": scoring_result.confidence_score,
            "event_input_count": len(event_inputs),
        }

    def _run_event_scan_if_due(self, now: datetime) -> dict:
        latest = self.repository.get_latest_run_by_job(job_name="event_scan")
        if latest and latest.get("status") == "running":
            return {
                "scheduled": True,
                "executed": False,
                "reason": "previous_run_in_progress",
                "cadence_minutes": self.event_scan_cadence_minutes,
                "active_run_id": latest.get("run_id"),
            }

        decision = self._due_decision(
            latest_run=latest,
            cadence_minutes=self.event_scan_cadence_minutes,
            now=now,
        )
        if not decision.due:
            return {
                "scheduled": True,
                "executed": False,
                "reason": "cadence_not_due",
                "cadence_minutes": self.event_scan_cadence_minutes,
                "minutes_since_last_run": decision.minutes_since_last_run,
                "minutes_until_due": decision.minutes_until_due,
            }

        self.logger.info("scheduler: running event-scan cycle")
        run_id = str(uuid.uuid4())
        started_at = utcnow_iso()
        self.repository.create_run(
            run_id=run_id,
            job_name="event_scan",
            status="running",
            started_at=started_at,
            notes="scope=scheduled_event_scan",
        )

        try:
            payload = self.event_scan_service.run_scan(now=now)
            self.repository.insert_run_output(
                run_id=run_id,
                output_type="event_scan_payload",
                payload=payload,
            )

            payload_status = payload.get("status", "completed")
            has_warnings = payload_status in {"completed_with_warnings", "failed", "scan_failed"}
            self.repository.insert_task_log(
                run_id=run_id,
                task_name="event_scan.run",
                level="warning" if has_warnings else "info",
                message="event scan run completed",
                details={
                    "status": payload_status,
                    "events_scanned": payload.get("events_scanned", 0),
                    "high_impact_count": payload.get("high_impact_count", 0),
                },
            )
            self.repository.complete_run(
                run_id=run_id,
                status="completed_with_errors" if has_warnings else "completed",
                completed_at=utcnow_iso(),
            )
        except Exception as exc:
            self.repository.insert_task_log(
                run_id=run_id,
                task_name="event_scan.run",
                level="error",
                message="event scan run failed",
                details={"error": str(exc)},
            )
            self.repository.complete_run(
                run_id=run_id,
                status="failed",
                completed_at=utcnow_iso(),
            )
            raise

        return {
            "scheduled": True,
            "executed": True,
            "cadence_minutes": self.event_scan_cadence_minutes,
            "event_scan_run_id": run_id,
            "status": payload.get("status"),
            "high_impact_count": payload.get("high_impact_count", 0),
        }

    def _due_decision(
        self,
        *,
        latest_run: dict | None,
        cadence_minutes: int,
        now: datetime,
    ) -> _ScheduleDecision:
        if not latest_run or not latest_run.get("started_at"):
            return _ScheduleDecision(
                due=True,
                minutes_since_last_run=None,
                minutes_until_due=0,
            )

        try:
            last_started = datetime.fromisoformat(latest_run["started_at"])
        except (TypeError, ValueError):
            return _ScheduleDecision(
                due=True,
                minutes_since_last_run=None,
                minutes_until_due=0,
            )

        if last_started.tzinfo is None:
            last_started = last_started.replace(tzinfo=timezone.utc)

        elapsed_minutes = max(
            0,
            int((now - last_started).total_seconds() // 60),
        )
        if elapsed_minutes >= cadence_minutes:
            return _ScheduleDecision(
                due=True,
                minutes_since_last_run=elapsed_minutes,
                minutes_until_due=0,
            )

        return _ScheduleDecision(
            due=False,
            minutes_since_last_run=elapsed_minutes,
            minutes_until_due=cadence_minutes - elapsed_minutes,
        )


def _configure_logger(level: str) -> logging.Logger:
    logger = logging.getLogger("agent_vader.scheduler")
    if not logger.handlers:
        logging.basicConfig(
            level=getattr(logging, level.upper(), logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


def build_scheduler_orchestrator(settings: Settings | None = None) -> SchedulerOrchestrator:
    loaded_settings = settings or get_settings()
    db = SQLiteDB(loaded_settings.db_path)
    db.ensure_schema()

    repository = IngestionRepository(db)
    ingestion_service = build_ingestion_service(settings=loaded_settings, ensure_schema=False)
    scoring_engine = build_scoring_engine(db_path=loaded_settings.db_path)
    logger = _configure_logger(loaded_settings.log_level)
    event_scan_service = build_event_scan_service(
        repository=repository,
        settings=loaded_settings,
        logger=logger,
    )

    return SchedulerOrchestrator(
        repository=repository,
        ingestion_service=ingestion_service,
        scoring_engine=scoring_engine,
        event_scan_service=event_scan_service,
        macro_cadence_minutes=loaded_settings.macro_analysis_cadence_minutes,
        event_scan_cadence_minutes=loaded_settings.event_scan_cadence_minutes,
        logger=logger,
    )
