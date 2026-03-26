from app.analysis.confidence_engine import ConfidenceInputs, calculate_confidence_score


def test_confidence_high_quality_path() -> None:
    score = calculate_confidence_score(
        ConfidenceInputs(
            all_mandatory_buckets_valid=True,
            no_mandatory_indicator_missing=True,
            most_recent_updates_fresh=True,
            aligned_bucket_count=4,
            event_clear_supported=True,
            missing_mandatory_count=0,
            missing_optional_count=0,
            stale_mandatory_count=0,
            stale_optional_count=0,
            inflation_labor_strong_opposition=False,
            financial_vs_inflation_strong_conflict=False,
            weak_or_ambiguous_event=False,
            weak_mandatory_bucket_count=0,
            fallback_heavy=False,
            stale_market_series_count=0,
            inflation_core_stale_pair=False,
            labor_core_stale_pair=False,
            hard_override_used=False,
        )
    )
    assert score == 100


def test_confidence_missing_indicator_cap_applies() -> None:
    score = calculate_confidence_score(
        ConfidenceInputs(
            all_mandatory_buckets_valid=False,
            no_mandatory_indicator_missing=False,
            most_recent_updates_fresh=False,
            aligned_bucket_count=2,
            event_clear_supported=False,
            missing_mandatory_count=3,
            missing_optional_count=1,
            stale_mandatory_count=0,
            stale_optional_count=0,
            inflation_labor_strong_opposition=False,
            financial_vs_inflation_strong_conflict=False,
            weak_or_ambiguous_event=False,
            weak_mandatory_bucket_count=0,
            fallback_heavy=False,
            stale_market_series_count=0,
            inflation_core_stale_pair=False,
            labor_core_stale_pair=False,
            hard_override_used=False,
        )
    )
    assert score <= 69


def test_confidence_weak_bucket_cap_is_strict() -> None:
    score = calculate_confidence_score(
        ConfidenceInputs(
            all_mandatory_buckets_valid=False,
            no_mandatory_indicator_missing=False,
            most_recent_updates_fresh=False,
            aligned_bucket_count=1,
            event_clear_supported=False,
            missing_mandatory_count=1,
            missing_optional_count=2,
            stale_mandatory_count=4,
            stale_optional_count=2,
            inflation_labor_strong_opposition=True,
            financial_vs_inflation_strong_conflict=True,
            weak_or_ambiguous_event=True,
            weak_mandatory_bucket_count=2,
            fallback_heavy=True,
            stale_market_series_count=2,
            inflation_core_stale_pair=True,
            labor_core_stale_pair=True,
            hard_override_used=True,
        )
    )
    assert score <= 54
