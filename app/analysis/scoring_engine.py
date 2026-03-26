from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from app.analysis.bias_mapper import clamp_score, map_bias_label, map_reliability_label
from app.analysis.confidence_engine import ConfidenceInputs, calculate_confidence_score
from app.analysis.event_override_engine import apply_event_overrides
from app.analysis.mixed_signal_rules import apply_mixed_signal_rules
from app.analysis.summary_builder import build_summary_text
from app.ingestion.registry import INDICATOR_REGISTRY
from app.ingestion.utils import utcnow_iso
from app.models.scoring_models import (
    BucketBreakdown,
    EventInput,
    IndicatorBreakdown,
    ScoreComputation,
)
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


BUCKET_WEIGHTS = {
    "inflation": 0.30,
    "labor": 0.20,
    "growth": 0.15,
    "consumer": 0.10,
    "financial_conditions": 0.20,
    "external_energy": 0.05,
}

INDICATOR_WEIGHTS = {
    "inflation": {"cpi": 0.25, "core_cpi": 0.30, "ppi": 0.15, "core_pce": 0.30},
    "labor": {
        "unemployment_rate": 0.35,
        "nonfarm_payrolls": 0.25,
        "jobless_claims": 0.20,
        "labor_force_participation": 0.05,
        "wages": 0.15,
    },
    "growth": {
        "gdp": 0.30,
        "retail_sales": 0.25,
        "industrial_production": 0.20,
        "housing_starts": 0.10,
        "housing_permits": 0.05,
        "pmi_ism": 0.10,
    },
    "consumer": {"consumer_spending": 0.70, "consumer_confidence": 0.30},
    "financial_conditions": {
        "treasury_2y_yield": 0.35,
        "treasury_10y_yield": 0.15,
        "yield_spread": 0.25,
        "credit_spreads": 0.25,
    },
    "external_energy": {"oil": 1.0},
}

MANDATORY_BUCKETS = {"inflation", "labor", "growth", "consumer", "financial_conditions"}


@dataclass
class _IndicatorState:
    indicator_name: str
    bucket_name: str
    is_mandatory: bool
    configured_weight: float
    is_missing: bool
    is_stale: bool
    freshness_label: str
    used_fallback: bool
    current_raw: float | None
    current_normalized: float | None
    previous_raw: float | None
    notes: str | None


class ScoringEngine:
    def __init__(self, *, repository: IngestionRepository, logger: logging.Logger) -> None:
        self.repository = repository
        self.logger = logger

    def analyze_run(self, *, source_run_id: str, events: list[EventInput] | None = None) -> ScoreComputation:
        events = events or []
        analysis_run_id = str(uuid.uuid4())
        self.repository.create_run(
            run_id=analysis_run_id,
            job_name="analysis_scoring",
            status="running",
            started_at=utcnow_iso(),
            notes=f"source_run_id={source_run_id}",
        )
        self._log(
            run_id=analysis_run_id,
            task_name="analysis.scoring",
            level="info",
            message="scoring start",
            details={"source_run_id": source_run_id, "event_count": len(events)},
        )

        rows = self.repository.list_indicator_values_for_run(source_run_id)
        if not rows:
            raise ValueError(f"No normalized indicator rows found for run '{source_run_id}'")

        indicator_states = self._build_indicator_states(source_run_id=source_run_id, rows=rows)
        bucket_breakdown, indicator_breakdown, pre_event_macro_score, bucket_scores = self._score_buckets(indicator_states)

        event_result = apply_event_overrides(
            pre_event_score=pre_event_macro_score,
            events=events,
            inflation_score=bucket_scores.get("inflation", 0.0),
            growth_score=bucket_scores.get("growth", 0.0),
            labor_score=bucket_scores.get("labor", 0.0),
            financial_score=bucket_scores.get("financial_conditions", 0.0),
        )
        self._log(
            run_id=analysis_run_id,
            task_name="analysis.event_override",
            level="info",
            message="event override application",
            details={
                "event_adjustment_total": event_result.adjustment_total,
                "hard_override_used": event_result.hard_override_used,
            },
        )

        disinflation_is_broad = self._is_broad_disinflation(indicator_states)
        mixed_adjusted = apply_mixed_signal_rules(
            score=pre_event_macro_score + event_result.adjustment_total,
            bucket_scores=bucket_scores,
            bucket_weights=BUCKET_WEIGHTS,
            event_is_strong=event_result.hard_override_used,
            disinflation_is_broad=disinflation_is_broad,
        )
        final_score = clamp_score(mixed_adjusted)
        final_bias = map_bias_label(final_score)

        confidence_inputs = self._build_confidence_inputs(
            bucket_breakdown=bucket_breakdown,
            indicator_states=indicator_states,
            bucket_scores=bucket_scores,
            event_clear_supported=event_result.clear_and_supported,
            weak_or_ambiguous_event=event_result.weak_or_ambiguous,
            hard_override_used=event_result.hard_override_used,
            source_run_id=source_run_id,
        )
        confidence_score = calculate_confidence_score(confidence_inputs)
        reliability_label = map_reliability_label(confidence_score)
        low_reliability_flag = confidence_score < 40
        self._log(
            run_id=analysis_run_id,
            task_name="analysis.confidence",
            level="info",
            message="confidence calculation",
            details={
                "confidence_score": confidence_score,
                "reliability_label": reliability_label,
                "missing_mandatory_count": confidence_inputs.missing_mandatory_count,
                "missing_optional_count": confidence_inputs.missing_optional_count,
                "stale_mandatory_count": confidence_inputs.stale_mandatory_count,
                "stale_optional_count": confidence_inputs.stale_optional_count,
                "weak_mandatory_bucket_count": confidence_inputs.weak_mandatory_bucket_count,
                "fallback_heavy": confidence_inputs.fallback_heavy,
            },
        )

        top_hawkish_bucket = max(bucket_scores, key=lambda item: bucket_scores[item])
        top_dovish_bucket = min(bucket_scores, key=lambda item: bucket_scores[item])

        missing_mandatory_count = sum(1 for item in indicator_states.values() if item.is_mandatory and item.is_missing)
        stale_mandatory_count = sum(1 for item in indicator_states.values() if item.is_mandatory and item.is_stale)
        used_fallback = any(item.used_fallback for item in indicator_states.values())

        summary_text = build_summary_text(
            final_bias=final_bias,
            final_score=final_score,
            confidence_score=confidence_score,
            reliability_label=reliability_label,
            top_hawkish_bucket=top_hawkish_bucket,
            top_dovish_bucket=top_dovish_bucket,
            event_adjustment_total=event_result.adjustment_total,
            missing_mandatory_count=missing_mandatory_count,
            stale_mandatory_count=stale_mandatory_count,
        )

        dashboard_payload = {
            "final_score": final_score,
            "final_bias": final_bias,
            "confidence_score": confidence_score,
            "reliability_label": reliability_label,
            "low_reliability_flag": low_reliability_flag,
            "event_adjustment_total": round(event_result.adjustment_total, 4),
            "hard_override_used": event_result.hard_override_used,
            "bucket_breakdown": [item.to_dict() for item in bucket_breakdown],
        }
        machine_payload = {
            "source_run_id": source_run_id,
            "analysis_run_id": analysis_run_id,
            "pre_event_macro_score": pre_event_macro_score,
            "final_score": final_score,
            "final_bias": final_bias,
            "confidence_score": confidence_score,
            "reliability_label": reliability_label,
            "low_reliability_flag": low_reliability_flag,
            "summary_text": summary_text,
            "bucket_breakdown": [item.to_dict() for item in bucket_breakdown],
            "indicator_breakdown": [item.to_dict() for item in indicator_breakdown],
            "event_adjustment_total": round(event_result.adjustment_total, 4),
            "hard_override_used": event_result.hard_override_used,
            "missing_mandatory_count": missing_mandatory_count,
            "stale_mandatory_count": stale_mandatory_count,
            "used_fallback": used_fallback,
            "dashboard_payload_json": dashboard_payload,
        }

        result = ScoreComputation(
            run_id=analysis_run_id,
            pre_event_macro_score=pre_event_macro_score,
            event_adjustment_total=round(event_result.adjustment_total, 4),
            final_score=final_score,
            final_bias=final_bias,
            confidence_score=confidence_score,
            reliability_label=reliability_label,
            low_reliability_flag=low_reliability_flag,
            hard_override_used=event_result.hard_override_used,
            used_fallback=used_fallback,
            missing_mandatory_count=missing_mandatory_count,
            stale_mandatory_count=stale_mandatory_count,
            summary_text=summary_text,
            bucket_breakdown=bucket_breakdown,
            indicator_breakdown=indicator_breakdown,
            dashboard_payload_json=dashboard_payload,
            machine_output_json=machine_payload,
        )

        self.repository.insert_run_output(
            run_id=analysis_run_id,
            output_type="dashboard_payload",
            payload=dashboard_payload,
        )
        self.repository.insert_run_output(
            run_id=analysis_run_id,
            output_type="machine_output",
            payload=machine_payload,
        )
        self.repository.complete_run(run_id=analysis_run_id, status="completed", completed_at=utcnow_iso())
        self._log(
            run_id=analysis_run_id,
            task_name="analysis.scoring",
            level="info",
            message="scoring end",
            details={"final_score": final_score, "final_bias": final_bias},
        )
        self._log(
            run_id=analysis_run_id,
            task_name="analysis.result",
            level="info",
            message="final result generation",
            details={
                "confidence_score": confidence_score,
                "reliability_label": reliability_label,
                "low_reliability_flag": low_reliability_flag,
            },
        )
        return result

    def _build_indicator_states(self, *, source_run_id: str, rows: list[dict]) -> dict[str, _IndicatorState]:
        row_by_indicator: dict[str, dict] = {}
        for row in rows:
            row_by_indicator[row["indicator_name"]] = row

        states: dict[str, _IndicatorState] = {}

        for bucket_name, indicator_weights in INDICATOR_WEIGHTS.items():
            for indicator_name, configured_weight in indicator_weights.items():
                definition = INDICATOR_REGISTRY[indicator_name]
                row = row_by_indicator.get(indicator_name)
                previous_row = self.repository.get_previous_indicator_row(
                    indicator_name=indicator_name,
                    run_id=source_run_id,
                )
                previous_raw = previous_row["value_raw"] if previous_row else None

                if row is None:
                    states[indicator_name] = _IndicatorState(
                        indicator_name=indicator_name,
                        bucket_name=bucket_name,
                        is_mandatory=definition.is_mandatory,
                        configured_weight=configured_weight,
                        is_missing=True,
                        is_stale=False,
                        freshness_label="missing",
                        used_fallback=False,
                        current_raw=None,
                        current_normalized=None,
                        previous_raw=previous_raw,
                        notes="missing indicator row for analysis source run",
                    )
                    continue

                states[indicator_name] = _IndicatorState(
                    indicator_name=indicator_name,
                    bucket_name=bucket_name,
                    is_mandatory=definition.is_mandatory,
                    configured_weight=configured_weight,
                    is_missing=bool(row["is_missing"]),
                    is_stale=bool(row["is_stale"]),
                    freshness_label=row["freshness_label"],
                    used_fallback=bool(row["used_fallback"]),
                    current_raw=row["value_raw"],
                    current_normalized=row["value_normalized"],
                    previous_raw=previous_raw,
                    notes=row["notes"],
                )
        return states

    def _score_buckets(self, states: dict[str, _IndicatorState]) -> tuple[list[BucketBreakdown], list[IndicatorBreakdown], float, dict[str, float]]:
        bucket_breakdown: list[BucketBreakdown] = []
        indicator_breakdown: list[IndicatorBreakdown] = []
        bucket_scores: dict[str, float] = {}
        pre_event_score = 0.0

        for bucket_name, bucket_weight in BUCKET_WEIGHTS.items():
            indicator_weights = INDICATOR_WEIGHTS[bucket_name]
            bucket_indicators = [states[name] for name in indicator_weights]

            optional_missing_weight = sum(
                item.configured_weight for item in bucket_indicators if (not item.is_mandatory and item.is_missing)
            )
            redistribution_denominator = sum(
                item.configured_weight
                for item in bucket_indicators
                if (not item.is_missing) and (not item.is_stale)
            )

            bucket_directional_score = 0.0
            lost_coverage_weight = 0.0
            mandatory_directional_score = 0.0

            for item in bucket_indicators:
                effective_weight = item.configured_weight
                if (not item.is_mandatory) and item.is_missing and redistribution_denominator > 0:
                    effective_weight = 0.0
                elif (not item.is_missing) and (not item.is_stale) and optional_missing_weight > 0 and redistribution_denominator > 0:
                    effective_weight = item.configured_weight + (
                        optional_missing_weight * (item.configured_weight / redistribution_denominator)
                    )

                if item.is_missing or item.is_stale:
                    signal = 0.0
                    contribution = 0.0
                    lost_coverage_weight += item.configured_weight
                else:
                    signal = self._indicator_direction_signal(item, states)
                    contribution = signal * effective_weight
                    bucket_directional_score += contribution
                    if item.is_mandatory:
                        mandatory_directional_score += contribution

                indicator_breakdown.append(
                    IndicatorBreakdown(
                        indicator_name=item.indicator_name,
                        bucket_name=item.bucket_name,
                        is_mandatory=item.is_mandatory,
                        configured_weight=round(item.configured_weight, 4),
                        effective_weight=round(effective_weight, 4),
                        direction_signal=round(signal, 4),
                        contribution=round(contribution, 4),
                        is_missing=item.is_missing,
                        is_stale=item.is_stale,
                        freshness_label=item.freshness_label,
                        used_fallback=item.used_fallback,
                        notes=item.notes,
                    )
                )

            if abs(mandatory_directional_score) >= 0.35 and (mandatory_directional_score * bucket_directional_score) < 0:
                bucket_directional_score = 0.15 if mandatory_directional_score > 0 else -0.15

            coverage_ratio = max(0.0, 1.0 - lost_coverage_weight)
            weak_bucket = lost_coverage_weight > 0.60
            if lost_coverage_weight > 0.40:
                bucket_directional_score *= 0.75

            weighted_contribution = bucket_directional_score * bucket_weight
            pre_event_score += weighted_contribution
            bucket_scores[bucket_name] = bucket_directional_score

            bucket_breakdown.append(
                BucketBreakdown(
                    bucket_name=bucket_name,
                    bucket_weight=bucket_weight,
                    coverage_ratio=round(coverage_ratio, 4),
                    weak_bucket=weak_bucket,
                    directional_score=round(bucket_directional_score, 4),
                    weighted_contribution=round(weighted_contribution, 4),
                    mandatory_missing_count=sum(1 for item in bucket_indicators if item.is_mandatory and item.is_missing),
                    mandatory_stale_count=sum(1 for item in bucket_indicators if item.is_mandatory and item.is_stale),
                    optional_missing_count=sum(1 for item in bucket_indicators if (not item.is_mandatory) and item.is_missing),
                    optional_stale_count=sum(1 for item in bucket_indicators if (not item.is_mandatory) and item.is_stale),
                )
            )

        pre_event_score = clamp_score(pre_event_score)
        return bucket_breakdown, indicator_breakdown, pre_event_score, bucket_scores

    def _indicator_direction_signal(self, item: _IndicatorState, states: dict[str, _IndicatorState]) -> float:
        current = item.current_raw
        previous = item.previous_raw
        if current is None:
            return 0.0

        delta = None if previous is None else current - previous

        if item.indicator_name in {"cpi", "core_cpi", "ppi", "core_pce", "oil", "nonfarm_payrolls", "wages", "gdp", "retail_sales", "industrial_production", "consumer_spending", "treasury_2y_yield"}:
            return self._signal_from_delta(delta=delta)

        if item.indicator_name == "credit_spreads":
            return -self._signal_from_delta(delta=delta)

        if item.indicator_name in {"unemployment_rate", "jobless_claims"}:
            return -self._signal_from_delta(delta=delta)

        if item.indicator_name in {"housing_starts", "housing_permits", "consumer_confidence"}:
            return 0.5 * self._signal_from_delta(delta=delta)

        if item.indicator_name == "labor_force_participation":
            unemp = states.get("unemployment_rate")
            unemp_delta = None
            if unemp and unemp.current_raw is not None and unemp.previous_raw is not None:
                unemp_delta = unemp.current_raw - unemp.previous_raw
            if delta is None:
                return 0.0
            if delta > 0 and (unemp_delta is None or abs(unemp_delta) <= 0.05):
                return 0.5
            if delta <= -0.2:
                return -0.5
            return 0.0

        if item.indicator_name == "treasury_10y_yield":
            if delta is None:
                return 0.0
            inflation_state = self._signal_from_delta(
                delta=(states["core_cpi"].current_raw - states["core_cpi"].previous_raw)
                if states.get("core_cpi") and states["core_cpi"].current_raw is not None and states["core_cpi"].previous_raw is not None
                else None
            )
            growth_state = self._signal_from_delta(
                delta=(states["gdp"].current_raw - states["gdp"].previous_raw)
                if states.get("gdp") and states["gdp"].current_raw is not None and states["gdp"].previous_raw is not None
                else None
            )
            driver = inflation_state + growth_state
            if delta > 0 and driver >= 0:
                return 0.5
            if delta < 0 and driver <= 0:
                return -0.5
            return 0.0

        if item.indicator_name == "yield_spread":
            if delta is None:
                return 0.0
            growth_signal = self._signal_from_delta(
                delta=(states["gdp"].current_raw - states["gdp"].previous_raw)
                if states.get("gdp") and states["gdp"].current_raw is not None and states["gdp"].previous_raw is not None
                else None
            )
            credit_delta = None
            if states.get("credit_spreads") and states["credit_spreads"].current_raw is not None and states["credit_spreads"].previous_raw is not None:
                credit_delta = states["credit_spreads"].current_raw - states["credit_spreads"].previous_raw
            if delta < 0:
                return -1.0
            if delta > 0 and growth_signal > 0 and (credit_delta is None or credit_delta <= 0):
                return 0.5
            if delta > 0 and credit_delta is not None and credit_delta > 0:
                return -1.0
            return 0.0

        if item.indicator_name == "pmi_ism":
            if delta is None or previous is None:
                return 0.0
            if current >= 50 and delta > 0:
                return 1.0
            if current < 50 and delta < 0:
                return -1.0
            return 0.5 * self._signal_from_delta(delta=delta)

        return 0.0

    def _build_confidence_inputs(
        self,
        *,
        bucket_breakdown: list[BucketBreakdown],
        indicator_states: dict[str, _IndicatorState],
        bucket_scores: dict[str, float],
        event_clear_supported: bool,
        weak_or_ambiguous_event: bool,
        hard_override_used: bool,
        source_run_id: str,
    ) -> ConfidenceInputs:
        missing_mandatory_count = sum(1 for item in indicator_states.values() if item.is_mandatory and item.is_missing)
        missing_optional_count = sum(1 for item in indicator_states.values() if (not item.is_mandatory) and item.is_missing)
        stale_mandatory_count = sum(1 for item in indicator_states.values() if item.is_mandatory and item.is_stale)
        stale_optional_count = sum(1 for item in indicator_states.values() if (not item.is_mandatory) and item.is_stale)

        weak_mandatory_bucket_count = sum(
            1 for bucket in bucket_breakdown if bucket.bucket_name in MANDATORY_BUCKETS and bucket.weak_bucket
        )
        all_mandatory_buckets_valid = weak_mandatory_bucket_count == 0

        fresh_labels = {"fresh", "aging"}
        most_recent_updates_fresh = all(
            (not item.is_mandatory) or (item.freshness_label in fresh_labels and not item.is_stale)
            for item in indicator_states.values()
        )

        aligned_bucket_count = self._count_aligned_bucket_directions(bucket_scores)

        inflation_labor_strong_opposition = (
            bucket_scores.get("inflation", 0.0) * bucket_scores.get("labor", 0.0) < 0
            and abs(bucket_scores.get("inflation", 0.0)) >= 0.35
            and abs(bucket_scores.get("labor", 0.0)) >= 0.35
        )
        financial_vs_inflation_strong_conflict = (
            bucket_scores.get("financial_conditions", 0.0) * bucket_scores.get("inflation", 0.0) < 0
            and abs(bucket_scores.get("financial_conditions", 0.0)) >= 0.35
            and abs(bucket_scores.get("inflation", 0.0)) >= 0.35
        )

        fallback_count = self.repository.count_fallback_usage_for_run(source_run_id)
        fallback_heavy = fallback_count >= 6

        stale_market_series_count = sum(
            1
            for name in {"treasury_2y_yield", "treasury_10y_yield", "yield_spread", "credit_spreads"}
            if name in indicator_states and indicator_states[name].is_stale
        )

        inflation_core_stale_pair = (
            indicator_states.get("core_pce") is not None
            and indicator_states.get("core_cpi") is not None
            and indicator_states["core_pce"].is_stale
            and indicator_states["core_cpi"].is_stale
        )
        labor_core_stale_pair = (
            indicator_states.get("unemployment_rate") is not None
            and indicator_states.get("nonfarm_payrolls") is not None
            and indicator_states["unemployment_rate"].is_stale
            and indicator_states["nonfarm_payrolls"].is_stale
        )

        return ConfidenceInputs(
            all_mandatory_buckets_valid=all_mandatory_buckets_valid,
            no_mandatory_indicator_missing=missing_mandatory_count == 0,
            most_recent_updates_fresh=most_recent_updates_fresh,
            aligned_bucket_count=aligned_bucket_count,
            event_clear_supported=event_clear_supported,
            missing_mandatory_count=missing_mandatory_count,
            missing_optional_count=missing_optional_count,
            stale_mandatory_count=stale_mandatory_count,
            stale_optional_count=stale_optional_count,
            inflation_labor_strong_opposition=inflation_labor_strong_opposition,
            financial_vs_inflation_strong_conflict=financial_vs_inflation_strong_conflict,
            weak_or_ambiguous_event=weak_or_ambiguous_event,
            weak_mandatory_bucket_count=weak_mandatory_bucket_count,
            fallback_heavy=fallback_heavy,
            stale_market_series_count=stale_market_series_count,
            inflation_core_stale_pair=inflation_core_stale_pair,
            labor_core_stale_pair=labor_core_stale_pair,
            hard_override_used=hard_override_used,
        )

    def _count_aligned_bucket_directions(self, bucket_scores: dict[str, float]) -> int:
        positive = sum(1 for value in bucket_scores.values() if value > 0.1)
        negative = sum(1 for value in bucket_scores.values() if value < -0.1)
        return max(positive, negative)

    def _is_broad_disinflation(self, states: dict[str, _IndicatorState]) -> bool:
        names = ["cpi", "core_cpi", "ppi", "core_pce"]
        valid = [states[name] for name in names if name in states and not states[name].is_missing and not states[name].is_stale]
        if len(valid) < 3:
            return False
        falling = sum(1 for item in valid if item.previous_raw is not None and item.current_raw is not None and item.current_raw < item.previous_raw)
        return falling >= 3

    def _signal_from_delta(self, *, delta: float | None) -> float:
        if delta is None:
            return 0.0
        if delta > 0:
            return 1.0
        if delta < 0:
            return -1.0
        return 0.0

    def _log(
        self,
        *,
        run_id: str,
        task_name: str,
        level: str,
        message: str,
        details: dict | None = None,
    ) -> None:
        log_fn = {
            "info": self.logger.info,
            "warning": self.logger.warning,
            "error": self.logger.error,
        }.get(level, self.logger.info)
        log_fn(f"{task_name}: {message}")
        self.repository.insert_task_log(
            run_id=run_id,
            task_name=task_name,
            level=level,
            message=message,
            details=details,
        )


def build_scoring_engine(db_path: str, logger: logging.Logger | None = None) -> ScoringEngine:
    loaded_logger = logger or logging.getLogger("agent_vader.analysis")
    db = SQLiteDB(db_path)
    db.ensure_schema()
    repository = IngestionRepository(db)
    return ScoringEngine(repository=repository, logger=loaded_logger)
