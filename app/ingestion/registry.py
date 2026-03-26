from __future__ import annotations

from app.ingestion.types import Cadence, IndicatorDefinition, ValueKind


INDICATOR_REGISTRY: dict[str, IndicatorDefinition] = {
    "cpi": IndicatorDefinition(
        indicator_name="cpi",
        bucket_name="inflation",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bls",
        series_id="CPIAUCSL",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="year_over_year",
        transform_notes="Use latest CPI level for downstream inflation trend scoring.",
        value_kind=ValueKind.INDEX,
    ),
    "core_cpi": IndicatorDefinition(
        indicator_name="core_cpi",
        bucket_name="inflation",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bls",
        series_id="CPILFESL",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="year_over_year",
        transform_notes="Core CPI excludes food and energy.",
        value_kind=ValueKind.INDEX,
    ),
    "ppi": IndicatorDefinition(
        indicator_name="ppi",
        bucket_name="inflation",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bls",
        series_id="PPIACO",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="year_over_year",
        transform_notes="Producer-price pressure for upstream inflation monitoring.",
        value_kind=ValueKind.INDEX,
    ),
    "core_pce": IndicatorDefinition(
        indicator_name="core_pce",
        bucket_name="inflation",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bea",
        series_id="PCEPILFE",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="year_over_year",
        transform_notes="Fed-preferred inflation gauge for policy bias context.",
        value_kind=ValueKind.INDEX,
    ),
    "oil": IndicatorDefinition(
        indicator_name="oil",
        bucket_name="external_energy",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="eia",
        series_id="DCOILWTICO",
        cadence=Cadence.DAILY,
        freshness_threshold_days=7,
        comparison_basis="level",
        transform_notes="WTI oil spot proxy; track pass-through inflation risk.",
        value_kind=ValueKind.LEVEL,
    ),
    "unemployment_rate": IndicatorDefinition(
        indicator_name="unemployment_rate",
        bucket_name="labor",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bls",
        series_id="UNRATE",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="level",
        transform_notes="Headline unemployment rate from household survey.",
        value_kind=ValueKind.PERCENTAGE,
    ),
    "nonfarm_payrolls": IndicatorDefinition(
        indicator_name="nonfarm_payrolls",
        bucket_name="labor",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bls",
        series_id="PAYEMS",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="monthly_change",
        transform_notes="Payroll level; later logic derives trend and acceleration.",
        value_kind=ValueKind.LEVEL,
    ),
    "jobless_claims": IndicatorDefinition(
        indicator_name="jobless_claims",
        bucket_name="labor",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="dol",
        series_id="ICSA",
        cadence=Cadence.WEEKLY,
        freshness_threshold_days=21,
        comparison_basis="weekly_level",
        transform_notes="Weekly initial claims for labor softening detection.",
        value_kind=ValueKind.LEVEL,
    ),
    "gdp": IndicatorDefinition(
        indicator_name="gdp",
        bucket_name="growth",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bea",
        series_id="GDP",
        cadence=Cadence.QUARTERLY,
        freshness_threshold_days=160,
        comparison_basis="quarter_over_quarter_annualized",
        transform_notes="Nominal GDP level; downstream logic converts to growth signal.",
        value_kind=ValueKind.LEVEL,
    ),
    "retail_sales": IndicatorDefinition(
        indicator_name="retail_sales",
        bucket_name="growth",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="census",
        series_id="RSAFS",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="month_over_month",
        transform_notes="Advance retail sales series.",
        value_kind=ValueKind.LEVEL,
    ),
    "industrial_production": IndicatorDefinition(
        indicator_name="industrial_production",
        bucket_name="growth",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="federal_reserve",
        series_id="INDPRO",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="month_over_month",
        transform_notes="Federal Reserve industrial production index.",
        value_kind=ValueKind.INDEX,
    ),
    "consumer_spending": IndicatorDefinition(
        indicator_name="consumer_spending",
        bucket_name="consumer",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="bea",
        series_id="PCE",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="month_over_month",
        transform_notes="Personal consumption expenditures, nominal level.",
        value_kind=ValueKind.LEVEL,
    ),
    "treasury_2y_yield": IndicatorDefinition(
        indicator_name="treasury_2y_yield",
        bucket_name="financial_conditions",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="treasury",
        series_id="DGS2",
        cadence=Cadence.DAILY,
        freshness_threshold_days=7,
        comparison_basis="level",
        transform_notes="Daily constant maturity 2Y Treasury yield.",
        value_kind=ValueKind.PERCENTAGE,
    ),
    "treasury_10y_yield": IndicatorDefinition(
        indicator_name="treasury_10y_yield",
        bucket_name="financial_conditions",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="treasury",
        series_id="DGS10",
        cadence=Cadence.DAILY,
        freshness_threshold_days=7,
        comparison_basis="level",
        transform_notes="Daily constant maturity 10Y Treasury yield.",
        value_kind=ValueKind.PERCENTAGE,
    ),
    "yield_spread": IndicatorDefinition(
        indicator_name="yield_spread",
        bucket_name="financial_conditions",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="treasury",
        series_id="T10Y2Y",
        cadence=Cadence.DAILY,
        freshness_threshold_days=7,
        comparison_basis="level",
        transform_notes="10Y minus 2Y spread (already provided by FRED series).",
        value_kind=ValueKind.SPREAD,
    ),
    "credit_spreads": IndicatorDefinition(
        indicator_name="credit_spreads",
        bucket_name="financial_conditions",
        is_mandatory=True,
        preferred_source="fred",
        fallback_source="federal_reserve",
        series_id="BAA10Y",
        cadence=Cadence.DAILY,
        freshness_threshold_days=14,
        comparison_basis="level",
        transform_notes="Moody's BAA minus 10Y Treasury spread proxy.",
        value_kind=ValueKind.SPREAD,
    ),
    "labor_force_participation": IndicatorDefinition(
        indicator_name="labor_force_participation",
        bucket_name="labor",
        is_mandatory=False,
        preferred_source="fred",
        fallback_source="bls",
        series_id="CIVPART",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="level",
        transform_notes="Optional labor participation context signal.",
        value_kind=ValueKind.PERCENTAGE,
    ),
    "wages": IndicatorDefinition(
        indicator_name="wages",
        bucket_name="labor",
        is_mandatory=False,
        preferred_source="fred",
        fallback_source="bls",
        series_id="CES0500000003",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="year_over_year",
        transform_notes="Average hourly earnings, total private payrolls.",
        value_kind=ValueKind.LEVEL,
    ),
    "housing_starts": IndicatorDefinition(
        indicator_name="housing_starts",
        bucket_name="growth",
        is_mandatory=False,
        preferred_source="fred",
        fallback_source="census",
        series_id="HOUST",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="month_over_month",
        transform_notes="New privately owned housing units started.",
        value_kind=ValueKind.LEVEL,
    ),
    "housing_permits": IndicatorDefinition(
        indicator_name="housing_permits",
        bucket_name="growth",
        is_mandatory=False,
        preferred_source="fred",
        fallback_source="census",
        series_id="PERMIT",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="month_over_month",
        transform_notes="Privately owned housing permits authorized.",
        value_kind=ValueKind.LEVEL,
    ),
    "pmi_ism": IndicatorDefinition(
        indicator_name="pmi_ism",
        bucket_name="growth",
        is_mandatory=False,
        preferred_source="fred",
        fallback_source="ism",
        series_id="NAPM",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="diffusion_index",
        transform_notes="ISM manufacturing PMI diffusion index.",
        value_kind=ValueKind.INDEX,
    ),
    "consumer_confidence": IndicatorDefinition(
        indicator_name="consumer_confidence",
        bucket_name="consumer",
        is_mandatory=False,
        preferred_source="fred",
        fallback_source="conference_board",
        series_id="UMCSENT",
        cadence=Cadence.MONTHLY,
        freshness_threshold_days=60,
        comparison_basis="index_level",
        transform_notes="Consumer sentiment proxy for confidence shifts.",
        value_kind=ValueKind.INDEX,
    ),
}


MANDATORY_INDICATORS = {
    name for name, definition in INDICATOR_REGISTRY.items() if definition.is_mandatory
}
OPTIONAL_INDICATORS = {
    name for name, definition in INDICATOR_REGISTRY.items() if not definition.is_mandatory
}

BUCKET_ALIASES = {
    "external / energy": "external_energy",
    "external/energy": "external_energy",
    "external-energy": "external_energy",
    "external energy": "external_energy",
    "energy": "external_energy",
}


def get_indicator_definition(indicator_name: str) -> IndicatorDefinition:
    try:
        return INDICATOR_REGISTRY[indicator_name]
    except KeyError as exc:
        raise KeyError(f"Unknown indicator '{indicator_name}'") from exc


def list_indicator_definitions() -> list[IndicatorDefinition]:
    return sorted(INDICATOR_REGISTRY.values(), key=lambda item: item.indicator_name)


def normalize_bucket_name(bucket_name: str) -> str:
    normalized = bucket_name.strip().lower()
    return BUCKET_ALIASES.get(normalized, normalized.replace("/", "_").replace(" ", "_"))


def list_indicators_by_bucket(bucket_name: str) -> list[IndicatorDefinition]:
    normalized_bucket = normalize_bucket_name(bucket_name)
    return sorted(
        [
            definition
            for definition in INDICATOR_REGISTRY.values()
            if definition.bucket_name == normalized_bucket
        ],
        key=lambda item: item.indicator_name,
    )


def validate_registry() -> list[str]:
    errors: list[str] = []
    for name, definition in INDICATOR_REGISTRY.items():
        if name != definition.indicator_name:
            errors.append(f"Registry key mismatch for {name}")
        if not definition.bucket_name:
            errors.append(f"Missing bucket for {name}")
        if definition.preferred_source == "fred" and not definition.series_id:
            errors.append(f"Missing FRED series_id for {name}")
        if definition.freshness_threshold_days <= 0:
            errors.append(f"Invalid freshness_threshold_days for {name}")
    return errors
