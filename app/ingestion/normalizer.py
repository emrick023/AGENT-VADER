from __future__ import annotations

from app.ingestion.types import (
    FetchResult,
    FreshnessResult,
    IndicatorDefinition,
    NormalizedIndicatorRecord,
    ValueKind,
)


def normalize_indicator(
    *,
    definition: IndicatorDefinition,
    fetch_result: FetchResult,
    freshness_result: FreshnessResult,
    used_fallback: bool,
) -> NormalizedIndicatorRecord:
    is_missing = (
        not fetch_result.success
        or fetch_result.value is None
        or fetch_result.value_date is None
    )

    value_raw = None if is_missing else fetch_result.value
    value_normalized = _normalize_value(
        kind=definition.value_kind,
        current=fetch_result.value,
        previous=fetch_result.previous_value,
    )
    notes = _build_notes(
        definition=definition,
        fetch_result=fetch_result,
        freshness_result=freshness_result,
        is_missing=is_missing,
    )

    return NormalizedIndicatorRecord(
        indicator_name=definition.indicator_name,
        bucket_name=definition.bucket_name,
        value_raw=value_raw,
        value_normalized=value_normalized,
        value_date=fetch_result.value_date,
        source_name=fetch_result.source_name,
        source_type=fetch_result.source_type,
        source_priority=fetch_result.source_priority,
        used_fallback=used_fallback,
        is_missing=is_missing,
        is_stale=freshness_result.is_stale and not is_missing,
        freshness_label=freshness_result.indicator_freshness,
        notes=notes,
    )


def _normalize_value(
    *,
    kind: ValueKind,
    current: float | None,
    previous: float | None,
) -> float | None:
    if current is None:
        return None
    if kind == ValueKind.CHANGE_BASED:
        if previous is None:
            return None
        return current - previous
    return current


def _build_notes(
    *,
    definition: IndicatorDefinition,
    fetch_result: FetchResult,
    freshness_result: FreshnessResult,
    is_missing: bool,
) -> str | None:
    notes: list[str] = []
    if definition.transform_notes:
        notes.append(definition.transform_notes)
    if freshness_result.reason:
        notes.append(freshness_result.reason)
    if is_missing and fetch_result.error:
        notes.append(fetch_result.error)
    return " | ".join(notes) if notes else None
