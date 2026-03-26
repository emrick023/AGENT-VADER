from __future__ import annotations

import logging
import sqlite3
from datetime import date

from app.analysis.scoring_engine import ScoringEngine
from app.models.scoring_models import EventInput
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


BASELINE_VALUES = {
    "cpi": 100.0,
    "core_cpi": 100.0,
    "ppi": 100.0,
    "core_pce": 100.0,
    "oil": 80.0,
    "unemployment_rate": 4.0,
    "nonfarm_payrolls": 150.0,
    "jobless_claims": 220.0,
    "labor_force_participation": 62.5,
    "wages": 30.0,
    "gdp": 22000.0,
    "retail_sales": 700.0,
    "industrial_production": 100.0,
    "housing_starts": 1400.0,
    "housing_permits": 1500.0,
    "pmi_ism": 51.0,
    "consumer_spending": 17000.0,
    "consumer_confidence": 80.0,
    "treasury_2y_yield": 4.0,
    "treasury_10y_yield": 4.1,
    "yield_spread": -0.1,
    "credit_spreads": 2.0,
}


def _create_ingestion_run(repository: IngestionRepository, run_id: str) -> None:
    repository.create_run(
        run_id=run_id,
        job_name="ingestion",
        status="completed",
        started_at="2026-03-24T00:00:00+00:00",
        notes="test",
    )


def _insert_indicator_row(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    indicator_name: str,
    bucket_name: str,
    value_raw: float | None,
    is_missing: int = 0,
    is_stale: int = 0,
    used_fallback: int = 0,
) -> None:
    conn.execute(
        """
        INSERT INTO indicator_values (
            run_id, indicator_name, bucket_name, value_raw, value_normalized,
            value_date, source_name, source_type, source_priority, used_fallback,
            is_missing, is_stale, freshness_label, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            indicator_name,
            bucket_name,
            value_raw,
            value_raw,
            date(2026, 3, 24).isoformat() if value_raw is not None else None,
            "fred",
            "api",
            1,
            used_fallback,
            is_missing,
            is_stale,
            "stale" if is_stale else "fresh",
            "test",
            "2026-03-24T00:00:00+00:00",
        ),
    )


def _seed_run_values(
    db_path: str,
    current_values: dict[str, float],
    *,
    missing: set[str] | None = None,
    stale: set[str] | None = None,
    absent: set[str] | None = None,
) -> str:
    missing = missing or set()
    stale = stale or set()
    absent = absent or set()
    db = SQLiteDB(db_path)
    db.ensure_schema()
    repository = IngestionRepository(db)

    _create_ingestion_run(repository, "baseline-run")
    _create_ingestion_run(repository, "current-run")

    with db.connect() as conn:
        for indicator_name, value in BASELINE_VALUES.items():
            bucket = "external_energy" if indicator_name == "oil" else (
                "financial_conditions" if indicator_name in {"treasury_2y_yield", "treasury_10y_yield", "yield_spread", "credit_spreads"}
                else "labor" if indicator_name in {"unemployment_rate", "nonfarm_payrolls", "jobless_claims", "labor_force_participation", "wages"}
                else "inflation" if indicator_name in {"cpi", "core_cpi", "ppi", "core_pce"}
                else "growth" if indicator_name in {"gdp", "retail_sales", "industrial_production", "housing_starts", "housing_permits", "pmi_ism"}
                else "consumer"
            )
            _insert_indicator_row(
                conn,
                run_id="baseline-run",
                indicator_name=indicator_name,
                bucket_name=bucket,
                value_raw=value,
            )

        for indicator_name, value in current_values.items():
            if indicator_name in absent:
                continue
            bucket = "external_energy" if indicator_name == "oil" else (
                "financial_conditions" if indicator_name in {"treasury_2y_yield", "treasury_10y_yield", "yield_spread", "credit_spreads"}
                else "labor" if indicator_name in {"unemployment_rate", "nonfarm_payrolls", "jobless_claims", "labor_force_participation", "wages"}
                else "inflation" if indicator_name in {"cpi", "core_cpi", "ppi", "core_pce"}
                else "growth" if indicator_name in {"gdp", "retail_sales", "industrial_production", "housing_starts", "housing_permits", "pmi_ism"}
                else "consumer"
            )
            if indicator_name in missing:
                _insert_indicator_row(
                    conn,
                    run_id="current-run",
                    indicator_name=indicator_name,
                    bucket_name=bucket,
                    value_raw=None,
                    is_missing=1,
                )
            else:
                _insert_indicator_row(
                    conn,
                    run_id="current-run",
                    indicator_name=indicator_name,
                    bucket_name=bucket,
                    value_raw=value,
                    is_stale=1 if indicator_name in stale else 0,
                )

        conn.commit()
    return "current-run"


def test_scoring_engine_hawkish_output_and_storage(tmp_path) -> None:
    db_path = str(tmp_path / "scoring.db")
    current_values = {
        "cpi": 102.0,
        "core_cpi": 103.0,
        "ppi": 101.0,
        "core_pce": 102.0,
        "oil": 90.0,
        "unemployment_rate": 3.8,
        "nonfarm_payrolls": 200.0,
        "jobless_claims": 200.0,
        "labor_force_participation": 62.7,
        "wages": 31.0,
        "gdp": 22500.0,
        "retail_sales": 710.0,
        "industrial_production": 101.0,
        "housing_starts": 1450.0,
        "housing_permits": 1520.0,
        "pmi_ism": 53.0,
        "consumer_spending": 17100.0,
        "consumer_confidence": 82.0,
        "treasury_2y_yield": 4.2,
        "treasury_10y_yield": 4.3,
        "yield_spread": 0.0,
        "credit_spreads": 1.8,
    }
    run_id = _seed_run_values(db_path, current_values)

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring"),
    )
    result = engine.analyze_run(source_run_id=run_id, events=[EventInput(category="oil_supply_disruption", severity="minor")])

    assert result.final_score > 0.35
    assert result.final_bias == "hawkish"
    assert result.confidence_score >= 70
    assert "Fed bias hawkish" in result.summary_text

    conn = sqlite3.connect(db_path)
    try:
        output_count = conn.execute("SELECT COUNT(*) FROM run_outputs").fetchone()[0]
        required_logs = conn.execute(
            """
            SELECT COUNT(*)
            FROM task_logs
            WHERE task_name IN (
                'analysis.scoring',
                'analysis.event_override',
                'analysis.confidence',
                'analysis.result'
            )
            """
        ).fetchone()[0]
    finally:
        conn.close()

    assert output_count == 2
    assert required_logs >= 5


def test_scoring_engine_missing_mandatory_is_reflected_in_output(tmp_path) -> None:
    db_path = str(tmp_path / "missing.db")
    current_values = dict(BASELINE_VALUES)
    current_values["core_cpi"] = 101.0
    run_id = _seed_run_values(db_path, current_values, missing={"cpi"})

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring.missing"),
    )
    result = engine.analyze_run(source_run_id=run_id)

    assert result.missing_mandatory_count == 1
    assert result.confidence_score < 90
    assert any(item.indicator_name == "cpi" and item.is_missing for item in result.indicator_breakdown)


def test_mixed_signal_rule_caps_hawkish_outcome_without_strong_event(tmp_path) -> None:
    db_path = str(tmp_path / "mixed.db")
    current_values = dict(BASELINE_VALUES)
    current_values.update(
        {
            "cpi": 102.0,
            "core_cpi": 102.0,
            "ppi": 101.0,
            "core_pce": 102.0,
            "unemployment_rate": 4.4,
            "nonfarm_payrolls": 120.0,
            "jobless_claims": 260.0,
            "gdp": 21600.0,
            "retail_sales": 680.0,
            "industrial_production": 99.0,
        }
    )
    run_id = _seed_run_values(db_path, current_values)

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring.mixed"),
    )
    result = engine.analyze_run(source_run_id=run_id)

    assert result.final_score <= 0.34


def test_stale_mandatory_data_degrades_confidence(tmp_path) -> None:
    db_path = str(tmp_path / "stale.db")
    current_values = dict(BASELINE_VALUES)
    run_id = _seed_run_values(
        db_path,
        current_values,
        stale={
            "core_cpi",
            "core_pce",
            "unemployment_rate",
            "nonfarm_payrolls",
            "treasury_2y_yield",
            "treasury_10y_yield",
        },
    )

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring.stale"),
    )
    result = engine.analyze_run(source_run_id=run_id)

    assert result.stale_mandatory_count >= 5
    assert result.confidence_score <= 59


def test_credit_spread_widening_pushes_dovish_direction(tmp_path) -> None:
    db_path = str(tmp_path / "credit_spread.db")
    current_values = dict(BASELINE_VALUES)
    current_values["credit_spreads"] = 2.4
    run_id = _seed_run_values(db_path, current_values)

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring.credit"),
    )
    result = engine.analyze_run(source_run_id=run_id)

    assert result.final_score < 0.0


def test_missing_indicator_row_is_not_silently_ignored(tmp_path) -> None:
    db_path = str(tmp_path / "missing_row.db")
    current_values = dict(BASELINE_VALUES)
    run_id = _seed_run_values(db_path, current_values, absent={"cpi"})

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring.missing_row"),
    )
    result = engine.analyze_run(source_run_id=run_id)

    assert result.missing_mandatory_count >= 1
    assert any(item.indicator_name == "cpi" and item.is_missing for item in result.indicator_breakdown)


def test_low_reliability_is_visible_in_summary(tmp_path) -> None:
    db_path = str(tmp_path / "low_reliability.db")
    current_values = dict(BASELINE_VALUES)
    run_id = _seed_run_values(
        db_path,
        current_values,
        absent={
            "cpi",
            "core_cpi",
            "ppi",
            "core_pce",
            "unemployment_rate",
            "nonfarm_payrolls",
            "jobless_claims",
            "gdp",
            "retail_sales",
            "industrial_production",
        },
    )

    engine = ScoringEngine(
        repository=IngestionRepository(SQLiteDB(db_path)),
        logger=logging.getLogger("test.scoring.low_reliability"),
    )
    result = engine.analyze_run(source_run_id=run_id)

    assert result.low_reliability_flag is True
    assert "LOW RELIABILITY" in result.summary_text
