from __future__ import annotations


def _sign(value: float) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def apply_mixed_signal_rules(
    *,
    score: float,
    bucket_scores: dict[str, float],
    bucket_weights: dict[str, float],
    event_is_strong: bool,
    disinflation_is_broad: bool,
) -> float:
    inflation = bucket_scores.get("inflation", 0.0)
    labor = bucket_scores.get("labor", 0.0)
    growth = bucket_scores.get("growth", 0.0)
    financial = bucket_scores.get("financial_conditions", 0.0)

    if inflation > 0.2 and labor < -0.2 and growth < -0.2 and not event_is_strong:
        score = min(score, 0.34)

    if inflation < -0.2 and labor > 0.2 and financial > 0.2 and not disinflation_is_broad:
        score = max(score, -0.34)

    if _sign(inflation) != 0 and _sign(inflation) == -_sign(labor):
        if abs(inflation - labor) <= 0.2:
            score *= 0.6

    hawkish_count = 0
    dovish_count = 0
    hawkish_weight = 0.0
    dovish_weight = 0.0
    for bucket_name, value in bucket_scores.items():
        bucket_weight = bucket_weights.get(bucket_name, 0.0)
        if value > 0.1:
            hawkish_count += 1
            hawkish_weight += bucket_weight
        elif value < -0.1:
            dovish_count += 1
            dovish_weight += bucket_weight

    if hawkish_count == 3 and dovish_count == 3 and abs(hawkish_weight - dovish_weight) <= 0.1:
        return 0.0

    if -0.14 <= score <= 0.14:
        return score
    return score
