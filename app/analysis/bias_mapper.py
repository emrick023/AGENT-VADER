from __future__ import annotations


def clamp_score(value: float) -> float:
    return max(-1.0, min(1.0, round(value, 4)))


def map_bias_label(score: float) -> str:
    if score >= 0.35:
        return "hawkish"
    if score >= 0.15:
        return "mildly_hawkish"
    if score <= -0.35:
        return "dovish"
    if score <= -0.15:
        return "mildly_dovish"
    return "neutral_mixed"


def map_reliability_label(confidence_score: int) -> str:
    if confidence_score >= 85:
        return "high"
    if confidence_score >= 70:
        return "medium_high"
    if confidence_score >= 55:
        return "medium"
    if confidence_score >= 40:
        return "low"
    return "very_low"
