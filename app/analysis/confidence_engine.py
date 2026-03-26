from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ConfidenceInputs:
    all_mandatory_buckets_valid: bool
    no_mandatory_indicator_missing: bool
    most_recent_updates_fresh: bool
    aligned_bucket_count: int
    event_clear_supported: bool
    missing_mandatory_count: int
    missing_optional_count: int
    stale_mandatory_count: int
    stale_optional_count: int
    inflation_labor_strong_opposition: bool
    financial_vs_inflation_strong_conflict: bool
    weak_or_ambiguous_event: bool
    weak_mandatory_bucket_count: int
    fallback_heavy: bool
    stale_market_series_count: int
    inflation_core_stale_pair: bool
    labor_core_stale_pair: bool
    hard_override_used: bool


def calculate_confidence_score(inputs: ConfidenceInputs) -> int:
    score = 75

    if inputs.all_mandatory_buckets_valid:
        score += 10
    if inputs.no_mandatory_indicator_missing:
        score += 5
    if inputs.most_recent_updates_fresh:
        score += 5
    if inputs.aligned_bucket_count >= 4:
        score += 5
    if inputs.event_clear_supported:
        score += 5

    score -= 5 * inputs.missing_mandatory_count
    score -= 2 * inputs.missing_optional_count
    score -= 3 * inputs.stale_mandatory_count
    score -= 1 * inputs.stale_optional_count

    if inputs.inflation_labor_strong_opposition:
        score -= 10
    if inputs.financial_vs_inflation_strong_conflict:
        score -= 8
    if inputs.weak_or_ambiguous_event:
        score -= 5
    score -= 5 * inputs.weak_mandatory_bucket_count
    if inputs.weak_mandatory_bucket_count > 2:
        score -= 10
    if inputs.fallback_heavy:
        score -= 15
    if inputs.hard_override_used:
        score -= 5

    if inputs.inflation_core_stale_pair:
        score -= 6
    if inputs.labor_core_stale_pair:
        score -= 6
    if inputs.stale_market_series_count >= 2:
        score -= 8

    score = max(0, min(100, score))

    if inputs.missing_mandatory_count >= 3:
        score = min(score, 69)
    if inputs.weak_mandatory_bucket_count >= 2:
        score = min(score, 54)
    if inputs.stale_mandatory_count >= 5:
        score = min(score, 59)
    elif inputs.stale_mandatory_count >= 3:
        score = min(score, 74)

    return int(score)
