from datetime import date

from app.ingestion.freshness import evaluate_freshness
from app.ingestion.normalizer import normalize_indicator
from app.ingestion.registry import get_indicator_definition
from app.ingestion.types import FetchResult


def test_normalization_output_shape() -> None:
    definition = get_indicator_definition("cpi")
    fetch_result = FetchResult(
        indicator_name="cpi",
        success=True,
        source_name="fred",
        source_type="api",
        source_priority=1,
        value=315.2,
        value_date=date(2026, 3, 1),
        previous_value=314.5,
    )
    freshness = evaluate_freshness(
        value_date=fetch_result.value_date,
        as_of_date=date(2026, 3, 24),
        cadence=definition.cadence,
        stale_threshold_days=definition.freshness_threshold_days,
    )

    record = normalize_indicator(
        definition=definition,
        fetch_result=fetch_result,
        freshness_result=freshness,
        used_fallback=False,
    )

    payload = record.to_dict()
    assert payload["indicator_name"] == "cpi"
    assert payload["bucket_name"] == "inflation"
    assert payload["value_raw"] == 315.2
    assert payload["value_normalized"] == 315.2
    assert payload["source_name"] == "fred"
    assert payload["source_priority"] == 1
    assert payload["is_missing"] is False


def test_missing_record_not_marked_as_stale_data_point() -> None:
    definition = get_indicator_definition("cpi")
    fetch_result = FetchResult.failure(
        indicator_name="cpi",
        source_name="fred",
        source_type="api",
        source_priority=1,
        error="forced failure",
    )
    freshness = evaluate_freshness(
        value_date=None,
        as_of_date=date(2026, 3, 24),
        cadence=definition.cadence,
        stale_threshold_days=definition.freshness_threshold_days,
    )

    record = normalize_indicator(
        definition=definition,
        fetch_result=fetch_result,
        freshness_result=freshness,
        used_fallback=False,
    )

    assert record.is_missing is True
    assert record.is_stale is False
