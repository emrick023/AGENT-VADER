from __future__ import annotations

import logging
import uuid
from datetime import date

from app.config.settings import Settings, get_settings
from app.ingestion.fred_client import FredClient
from app.ingestion.freshness import evaluate_freshness
from app.ingestion.normalizer import normalize_indicator
from app.ingestion.publisher_client import PublisherClient
from app.ingestion.registry import (
    get_indicator_definition,
    list_indicator_definitions,
    list_indicators_by_bucket,
    validate_registry,
)
from app.ingestion.types import (
    FetchResult,
    FreshnessResult,
    IndicatorDefinition,
    NormalizedIndicatorRecord,
)
from app.ingestion.utils import utcnow_iso
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


def _configure_logger(level: str) -> logging.Logger:
    logger = logging.getLogger("agent_vader.ingestion")
    if not logger.handlers:
        logging.basicConfig(
            level=getattr(logging, level.upper(), logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


class IngestionService:
    def __init__(
        self,
        *,
        repository: IngestionRepository,
        fred_client: FredClient,
        publisher_client: PublisherClient,
        logger: logging.Logger,
    ) -> None:
        self.repository = repository
        self.fred_client = fred_client
        self.publisher_client = publisher_client
        self.logger = logger

    def run_all(self, *, as_of_date: date | None = None) -> dict:
        return self._run(
            indicators=list_indicator_definitions(),
            run_scope="all",
            as_of_date=as_of_date,
        )

    def run_indicator(self, indicator_name: str, *, as_of_date: date | None = None) -> dict:
        return self._run(
            indicators=[get_indicator_definition(indicator_name)],
            run_scope=f"indicator:{indicator_name}",
            as_of_date=as_of_date,
        )

    def run_bucket(self, bucket_name: str, *, as_of_date: date | None = None) -> dict:
        definitions = list_indicators_by_bucket(bucket_name)
        if not definitions:
            raise ValueError(f"Unknown or empty bucket '{bucket_name}'")
        return self._run(
            indicators=definitions,
            run_scope=f"bucket:{bucket_name}",
            as_of_date=as_of_date,
        )

    def _run(
        self,
        *,
        indicators: list[IndicatorDefinition],
        run_scope: str,
        as_of_date: date | None,
    ) -> dict:
        run_id = str(uuid.uuid4())
        as_of = as_of_date or date.today()
        started_at = utcnow_iso()

        self.repository.create_run(
            run_id=run_id,
            job_name="ingestion",
            status="running",
            started_at=started_at,
            notes=f"scope={run_scope}",
        )
        self._log(
            run_id=run_id,
            task_name="ingestion.run",
            level="info",
            message="ingestion run started",
            details={"scope": run_scope, "indicator_count": len(indicators)},
        )

        records: list[NormalizedIndicatorRecord] = []
        missing = 0
        stale = 0
        fallback_used = 0
        db_write_failures = 0

        for definition in indicators:
            record, record_used_fallback, db_write_ok = self._process_indicator(
                run_id=run_id,
                definition=definition,
                as_of_date=as_of,
            )
            records.append(record)
            if record.is_missing:
                missing += 1
            if record.is_stale:
                stale += 1
            if record_used_fallback:
                fallback_used += 1
            if not db_write_ok:
                db_write_failures += 1

        run_status = "completed_with_errors" if db_write_failures else "completed"
        self.repository.complete_run(
            run_id=run_id,
            status=run_status,
            completed_at=utcnow_iso(),
        )
        self._log(
            run_id=run_id,
            task_name="ingestion.run",
            level="info",
            message="ingestion run completed",
            details={
                "scope": run_scope,
                "processed": len(records),
                "missing": missing,
                "stale": stale,
                "fallback_used": fallback_used,
                "db_write_failures": db_write_failures,
            },
        )

        return {
            "run_id": run_id,
            "scope": run_scope,
            "as_of_date": as_of.isoformat(),
            "processed": len(records),
            "missing": missing,
            "stale": stale,
            "fallback_used": fallback_used,
            "db_write_failures": db_write_failures,
            "status": run_status,
            "items": [record.to_dict() for record in records],
        }

    def _process_indicator(
        self,
        *,
        run_id: str,
        definition: IndicatorDefinition,
        as_of_date: date,
    ) -> tuple[NormalizedIndicatorRecord, bool, bool]:
        self._log(
            run_id=run_id,
            task_name="ingestion.fetch",
            indicator_name=definition.indicator_name,
            level="info",
            message="fetch start",
            details={
                "preferred_source": definition.preferred_source,
                "fallback_source": definition.fallback_source,
            },
        )

        fetch_result = self._fetch_primary(definition)
        used_fallback = False
        primary_error = fetch_result.error or "unknown primary failure"

        if fetch_result.success:
            self._log(
                run_id=run_id,
                task_name="ingestion.fetch",
                indicator_name=definition.indicator_name,
                level="info",
                message="fetch success",
                details={
                    "source": fetch_result.source_name,
                    "value_date": fetch_result.value_date.isoformat()
                    if fetch_result.value_date
                    else None,
                },
            )
        else:
            self._log(
                run_id=run_id,
                task_name="ingestion.fetch",
                indicator_name=definition.indicator_name,
                level="warning",
                message="fetch fail",
                details={
                    "source": fetch_result.source_name,
                    "error": fetch_result.error,
                },
            )
            if definition.fallback_source:
                self._log(
                    run_id=run_id,
                    task_name="ingestion.fallback",
                    indicator_name=definition.indicator_name,
                    level="info",
                    message="fallback start",
                    details={"fallback_source": definition.fallback_source},
                )
                fallback_result = self.publisher_client.fetch_indicator(definition)
                if fallback_result.success:
                    fetch_result = fallback_result
                    used_fallback = True
                    self._log(
                        run_id=run_id,
                        task_name="ingestion.fallback",
                        indicator_name=definition.indicator_name,
                        level="info",
                        message="fallback used",
                        details={"source": fallback_result.source_name},
                    )
                else:
                    combined_error = (
                        f"primary[{definition.preferred_source}]: {primary_error}; "
                        f"fallback[{definition.fallback_source}]: "
                        f"{fallback_result.error or 'unknown fallback failure'}"
                    )
                    fetch_result = FetchResult.failure(
                        indicator_name=definition.indicator_name,
                        source_name=definition.preferred_source,
                        source_type="multi_source",
                        source_priority=9,
                        error=combined_error,
                    )
                    self._log(
                        run_id=run_id,
                        task_name="ingestion.fallback",
                        indicator_name=definition.indicator_name,
                        level="error",
                        message="fallback fail",
                        details={"error": fallback_result.error},
                    )

        freshness = evaluate_freshness(
            value_date=fetch_result.value_date,
            as_of_date=as_of_date,
            cadence=definition.cadence,
            stale_threshold_days=definition.freshness_threshold_days,
        )

        record = normalize_indicator(
            definition=definition,
            fetch_result=fetch_result,
            freshness_result=freshness,
            used_fallback=used_fallback,
        )

        self._log(
            run_id=run_id,
            task_name="ingestion.normalize",
            indicator_name=definition.indicator_name,
            level="info",
            message="normalization complete",
            details={
                "is_missing": record.is_missing,
                "is_stale": record.is_stale,
                "freshness_label": record.freshness_label,
            },
        )

        if record.is_missing:
            self._log(
                run_id=run_id,
                task_name="ingestion.state",
                indicator_name=definition.indicator_name,
                level="warning",
                message="missing detection",
                details={"reason": fetch_result.error},
            )
            if definition.is_mandatory:
                self.repository.insert_system_alert(
                    run_id=run_id,
                    alert_type="critical_data_missing",
                    severity="error",
                    indicator_name=definition.indicator_name,
                    message=(
                        f"Mandatory indicator '{definition.indicator_name}' is missing "
                        "after primary and fallback fetch attempts"
                    ),
                )

        if not record.is_missing and record.is_stale:
            self._log(
                run_id=run_id,
                task_name="ingestion.state",
                indicator_name=definition.indicator_name,
                level="warning",
                message="stale detection",
                details={"value_date": record.value_date.isoformat() if record.value_date else None},
            )
            if definition.is_mandatory:
                self.repository.insert_system_alert(
                    run_id=run_id,
                    alert_type="critical_data_stale",
                    severity="warning",
                    indicator_name=definition.indicator_name,
                    message=(
                        f"Mandatory indicator '{definition.indicator_name}' is stale "
                        f"(value_date={record.value_date.isoformat() if record.value_date else 'n/a'})"
                    ),
                )

        db_write_ok = self._persist_record(
            run_id=run_id,
            definition=definition,
            record=record,
            as_of_date=as_of_date,
            freshness=freshness,
        )

        return record, used_fallback, db_write_ok

    def _fetch_primary(self, definition: IndicatorDefinition) -> FetchResult:
        if definition.preferred_source == "fred":
            return self.fred_client.fetch_indicator(definition)

        if definition.preferred_source == "publisher":
            return self.publisher_client.fetch_indicator(definition)

        return FetchResult.failure(
            indicator_name=definition.indicator_name,
            source_name=definition.preferred_source,
            source_type="unknown",
            source_priority=9,
            error=f"Unsupported preferred source '{definition.preferred_source}'",
        )

    def _persist_record(
        self,
        *,
        run_id: str,
        definition: IndicatorDefinition,
        record: NormalizedIndicatorRecord,
        as_of_date: date,
        freshness: FreshnessResult,
    ) -> bool:
        try:
            self.repository.insert_indicator_value(run_id=run_id, record=record)
            self.repository.upsert_data_freshness(
                run_id=run_id,
                indicator_name=definition.indicator_name,
                cadence=definition.cadence.value,
                threshold_days=definition.freshness_threshold_days,
                as_of_date=as_of_date,
                freshness=freshness,
            )
            self._log(
                run_id=run_id,
                task_name="ingestion.storage",
                indicator_name=definition.indicator_name,
                level="info",
                message="database write success",
            )
            return True
        except Exception as exc:  # pragma: no cover - guard path
            self._log(
                run_id=run_id,
                task_name="ingestion.storage",
                indicator_name=definition.indicator_name,
                level="error",
                message="database write fail",
                details={"error": str(exc)},
            )
            return False

    def _log(
        self,
        *,
        run_id: str,
        task_name: str,
        level: str,
        message: str,
        indicator_name: str | None = None,
        details: dict | None = None,
    ) -> None:
        log_fn = {
            "info": self.logger.info,
            "warning": self.logger.warning,
            "error": self.logger.error,
        }.get(level, self.logger.info)

        suffix = f" indicator={indicator_name}" if indicator_name else ""
        log_fn(f"{task_name}: {message}{suffix}")

        try:
            self.repository.insert_task_log(
                run_id=run_id,
                task_name=task_name,
                indicator_name=indicator_name,
                level=level,
                message=message,
                details=details,
            )
        except Exception as exc:  # pragma: no cover - guard path
            self.logger.error("failed to persist task log: %s", exc)


def build_ingestion_service(
    settings: Settings | None = None,
    *,
    ensure_schema: bool = True,
) -> IngestionService:
    registry_errors = validate_registry()
    if registry_errors:
        raise ValueError(
            "Indicator registry validation failed: " + "; ".join(registry_errors)
        )

    loaded_settings = settings or get_settings()
    db = SQLiteDB(loaded_settings.db_path)
    if ensure_schema:
        db.ensure_schema()

    repository = IngestionRepository(db)
    logger = _configure_logger(loaded_settings.log_level)
    fred_client = FredClient(
        api_key=loaded_settings.fred_api_key,
        base_url=loaded_settings.fred_base_url,
    )
    publisher_client = PublisherClient()
    return IngestionService(
        repository=repository,
        fred_client=fred_client,
        publisher_client=publisher_client,
        logger=logger,
    )
