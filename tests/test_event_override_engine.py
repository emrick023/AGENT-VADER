from app.analysis.event_override_engine import apply_event_overrides
from app.models.scoring_models import EventInput


def test_major_oil_supply_disruption_uses_hard_override_when_not_strongly_opposite() -> None:
    result = apply_event_overrides(
        pre_event_score=0.10,
        events=[
            EventInput(
                category="oil_supply_disruption",
                severity="major",
                evidence_current=True,
                credible=True,
                transmission_clear=True,
            )
        ],
        inflation_score=0.4,
        growth_score=0.1,
        labor_score=0.1,
        financial_score=0.1,
    )

    assert result.adjustment_total == 0.20
    assert result.hard_override_used is True
    assert result.clear_and_supported is True


def test_adjustment_is_capped_to_max_jump_per_run() -> None:
    result = apply_event_overrides(
        pre_event_score=-0.1,
        events=[
            EventInput(category="oil_supply_disruption", severity="major"),
            EventInput(category="oil_supply_disruption", severity="major"),
        ],
        inflation_score=0.2,
        growth_score=-0.1,
        labor_score=-0.1,
        financial_score=0.0,
    )

    assert result.adjustment_total == 0.25


def test_unresolved_event_is_treated_as_weak() -> None:
    result = apply_event_overrides(
        pre_event_score=0.0,
        events=[
            EventInput(
                category="banking_stress",
                severity="moderate",
                resolved=True,
            )
        ],
        inflation_score=0.0,
        growth_score=0.0,
        labor_score=0.0,
        financial_score=0.0,
    )

    assert result.adjustment_total == 0.0
    assert result.weak_or_ambiguous is True


def test_event_category_and_channel_normalization_with_locked_labels() -> None:
    result = apply_event_overrides(
        pre_event_score=0.05,
        events=[
            EventInput(
                category="war escalation",
                severity="major",
                dominant_channel="growth-risk dominant",
                evidence_current=True,
                credible=True,
                transmission_clear=True,
            )
        ],
        inflation_score=0.2,
        growth_score=-0.3,
        labor_score=-0.2,
        financial_score=-0.1,
    )

    assert result.adjustment_total == -0.2
    assert result.hard_override_used is True
