from __future__ import annotations

from dataclasses import dataclass

from app.models.scoring_models import EventInput


SEVERITY_TO_MAGNITUDE = {"minor": 0.05, "moderate": 0.10, "major": 0.20}
CATEGORY_ALIASES = {
    "war_escalation": "war_escalation",
    "oil_supply_disruption": "oil_supply_disruption",
    "banking_stress": "banking_stress",
    "tariff_sanctions_shock": "tariff_sanctions_shock",
    "major_central_bank_surprise": "major_central_bank_surprise",
    "shipping_disruption": "shipping_disruption",
    "recession_risk_event": "recession_risk_event",
}
CHANNEL_ALIASES = {
    "oil_inflation": "oil_inflation",
    "oil_inflation_shock_dominant": "oil_inflation",
    "growth_risk": "growth_risk",
    "growth_risk_dominant": "growth_risk",
    "inflationary": "inflationary",
    "growth_disinflationary": "growth_disinflationary",
    "growth_damaging_and_disinflationary": "growth_disinflationary",
    "inflation_supply": "inflation_supply",
    "inflation_supply_driven": "inflation_supply",
    "demand_collapse": "demand_collapse",
    "demand_collapse_driven": "demand_collapse",
}
DIRECTION_ALIASES = {
    "hawkish": "hawkish",
    "hawkish_surprise": "hawkish",
    "dovish": "dovish",
    "dovish_surprise": "dovish",
}
SUPPORTED_CATEGORIES = {
    "war_escalation",
    "oil_supply_disruption",
    "banking_stress",
    "tariff_sanctions_shock",
    "major_central_bank_surprise",
    "shipping_disruption",
    "recession_risk_event",
}


@dataclass(frozen=True)
class EventOverrideResult:
    adjustment_total: float
    hard_override_used: bool
    clear_and_supported: bool
    weak_or_ambiguous: bool


def _normalize_token(value: str | None) -> str:
    if not value:
        return ""
    normalized = value.strip().lower()
    normalized = normalized.replace("-", "_").replace("/", "_").replace(" ", "_")
    while "__" in normalized:
        normalized = normalized.replace("__", "_")
    return normalized


def _normalize_category(value: str) -> str:
    cleaned = _normalize_token(value)
    return CATEGORY_ALIASES.get(cleaned, cleaned)


def _normalize_channel(value: str | None) -> str:
    cleaned = _normalize_token(value)
    return CHANNEL_ALIASES.get(cleaned, cleaned)


def _normalize_direction(value: str | None) -> str:
    cleaned = _normalize_token(value)
    return DIRECTION_ALIASES.get(cleaned, cleaned)


def _resolve_event_direction(
    *,
    category: str,
    direction: str,
    dominant_channel: str,
    inflation_score: float,
    growth_score: float,
    labor_score: float,
    financial_score: float,
) -> int:

    if category == "oil_supply_disruption":
        return 1
    if category == "banking_stress":
        return -1
    if category == "recession_risk_event":
        return -1

    if category == "war_escalation":
        if dominant_channel == "oil_inflation":
            return 1
        if dominant_channel == "growth_risk":
            return -1
        return 1 if inflation_score >= abs(growth_score) else -1

    if category == "tariff_sanctions_shock":
        if dominant_channel == "inflationary":
            return 1
        if dominant_channel == "growth_disinflationary":
            return -1
        return 1 if inflation_score > 0 else -1

    if category == "major_central_bank_surprise":
        if direction == "hawkish":
            return 1
        if direction == "dovish":
            return -1
        return 0

    if category == "shipping_disruption":
        if dominant_channel == "inflation_supply":
            return 1
        if dominant_channel == "demand_collapse":
            return -1
        return 1 if inflation_score + financial_score >= labor_score + growth_score else -1

    return 0


def apply_event_overrides(
    *,
    pre_event_score: float,
    events: list[EventInput],
    inflation_score: float,
    growth_score: float,
    labor_score: float,
    financial_score: float,
) -> EventOverrideResult:
    adjustment_total = 0.0
    hard_override_used = False
    clear_supported_events = 0
    weak_events = 0

    for event in events:
        category = _normalize_category(event.category)
        if category not in SUPPORTED_CATEGORIES or event.resolved:
            weak_events += 1
            continue

        severity = _normalize_token(event.severity)
        magnitude = SEVERITY_TO_MAGNITUDE.get(severity, 0.0)
        direction = _resolve_event_direction(
            category=category,
            direction=_normalize_direction(event.direction),
            dominant_channel=_normalize_channel(event.dominant_channel),
            inflation_score=inflation_score,
            growth_score=growth_score,
            labor_score=labor_score,
            financial_score=financial_score,
        )
        if direction == 0 or magnitude == 0.0:
            weak_events += 1
            continue

        clear = event.evidence_current and event.credible and event.transmission_clear
        if clear:
            clear_supported_events += 1
        else:
            weak_events += 1

        event_adj = magnitude * direction
        if severity == "major" and clear:
            opposite = pre_event_score * event_adj < 0
            strongly_opposite = opposite and abs(pre_event_score) >= 0.35
            if not strongly_opposite:
                hard_override_used = True

        adjustment_total += event_adj

    if adjustment_total > 0.25:
        adjustment_total = 0.25
    if adjustment_total < -0.25:
        adjustment_total = -0.25

    return EventOverrideResult(
        adjustment_total=adjustment_total,
        hard_override_used=hard_override_used,
        clear_and_supported=clear_supported_events > 0,
        weak_or_ambiguous=weak_events > 0,
    )
