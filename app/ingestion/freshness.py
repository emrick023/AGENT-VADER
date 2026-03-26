from __future__ import annotations

from datetime import date

from app.ingestion.types import Cadence, FreshnessResult


CURRENT_WINDOWS_DAYS = {
    Cadence.DAILY: 2,
    Cadence.WEEKLY: 10,
    Cadence.MONTHLY: 40,
    Cadence.QUARTERLY: 110,
}


def evaluate_freshness(
    *,
    value_date: date | None,
    as_of_date: date,
    cadence: Cadence,
    stale_threshold_days: int,
) -> FreshnessResult:
    if value_date is None:
        return FreshnessResult(
            indicator_freshness="stale",
            source_freshness="unavailable",
            dashboard_freshness="stale",
            age_days=None,
            is_missing=True,
            is_stale=True,
            reason="No value date available",
        )

    age_days = (as_of_date - value_date).days
    if age_days < 0:
        age_days = 0

    current_window_days = CURRENT_WINDOWS_DAYS[cadence]
    if age_days <= current_window_days:
        return FreshnessResult(
            indicator_freshness="fresh",
            source_freshness="current",
            dashboard_freshness="current",
            age_days=age_days,
            is_missing=False,
            is_stale=False,
        )

    if age_days <= stale_threshold_days:
        return FreshnessResult(
            indicator_freshness="aging",
            source_freshness="delayed",
            dashboard_freshness="degraded",
            age_days=age_days,
            is_missing=False,
            is_stale=False,
            reason="Observation has exceeded normal cadence window",
        )

    return FreshnessResult(
        indicator_freshness="stale",
        source_freshness="stale",
        dashboard_freshness="stale",
        age_days=age_days,
        is_missing=False,
        is_stale=True,
        reason="Observation exceeded stale threshold",
    )
