from app.ingestion.registry import (
    INDICATOR_REGISTRY,
    MANDATORY_INDICATORS,
    OPTIONAL_INDICATORS,
    list_indicators_by_bucket,
    validate_registry,
)


def test_registry_contains_required_indicators() -> None:
    required = {
        "cpi",
        "core_cpi",
        "ppi",
        "core_pce",
        "oil",
        "unemployment_rate",
        "nonfarm_payrolls",
        "jobless_claims",
        "gdp",
        "retail_sales",
        "industrial_production",
        "consumer_spending",
        "treasury_2y_yield",
        "treasury_10y_yield",
        "yield_spread",
        "credit_spreads",
    }
    assert required.issubset(set(INDICATOR_REGISTRY))


def test_registry_contains_optional_indicators() -> None:
    optional = {
        "labor_force_participation",
        "wages",
        "housing_starts",
        "housing_permits",
        "pmi_ism",
        "consumer_confidence",
    }
    assert optional.issubset(set(OPTIONAL_INDICATORS))


def test_registry_validity_checks() -> None:
    assert validate_registry() == []
    assert MANDATORY_INDICATORS.isdisjoint(OPTIONAL_INDICATORS)


def test_bucket_alias_resolution() -> None:
    bucket_items = list_indicators_by_bucket("external / energy")
    assert any(item.indicator_name == "oil" for item in bucket_items)
