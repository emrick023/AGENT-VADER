from datetime import date

from app.ingestion.freshness import evaluate_freshness
from app.ingestion.types import Cadence


def test_freshness_fresh_state() -> None:
    result = evaluate_freshness(
        value_date=date(2026, 3, 23),
        as_of_date=date(2026, 3, 24),
        cadence=Cadence.DAILY,
        stale_threshold_days=7,
    )
    assert result.indicator_freshness == "fresh"
    assert result.source_freshness == "current"
    assert result.dashboard_freshness == "current"


def test_freshness_aging_state() -> None:
    result = evaluate_freshness(
        value_date=date(2026, 2, 1),
        as_of_date=date(2026, 3, 24),
        cadence=Cadence.MONTHLY,
        stale_threshold_days=60,
    )
    assert result.indicator_freshness == "aging"
    assert result.source_freshness == "delayed"
    assert result.dashboard_freshness == "degraded"


def test_freshness_stale_state() -> None:
    result = evaluate_freshness(
        value_date=date(2025, 12, 1),
        as_of_date=date(2026, 3, 24),
        cadence=Cadence.MONTHLY,
        stale_threshold_days=60,
    )
    assert result.indicator_freshness == "stale"
    assert result.source_freshness == "stale"
    assert result.dashboard_freshness == "stale"


def test_freshness_unavailable_state() -> None:
    result = evaluate_freshness(
        value_date=None,
        as_of_date=date(2026, 3, 24),
        cadence=Cadence.QUARTERLY,
        stale_threshold_days=160,
    )
    assert result.indicator_freshness == "stale"
    assert result.source_freshness == "unavailable"
    assert result.dashboard_freshness == "stale"
    assert result.is_missing
