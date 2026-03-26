from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Settings:
    db_path: str
    fred_api_key: str | None
    fred_base_url: str
    log_level: str
    macro_analysis_cadence_minutes: int
    event_scan_cadence_minutes: int
    event_scan_feed_urls: tuple[str, ...]
    event_scan_lookback_hours: int
    event_scan_max_events: int
    low_noise_min_confidence: int
    retention_window_days: int


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _csv_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        return default
    items = tuple(item.strip() for item in raw.split(",") if item.strip())
    return items or default


DEFAULT_EVENT_SCAN_FEED_URLS = (
    "https://www.federalreserve.gov/feeds/press_all.xml",
    "https://public.govdelivery.com/topics/USTREAS_49/feed.rss",
    "https://www.eia.gov/rss/todayinenergy.xml",
)


def get_settings() -> Settings:
    return Settings(
        db_path=os.getenv("AGENT_VADER_DB_PATH", "data/agent_vader.db"),
        fred_api_key=os.getenv("FRED_API_KEY"),
        fred_base_url=os.getenv(
            "AGENT_VADER_FRED_BASE_URL",
            "https://api.stlouisfed.org/fred/series/observations",
        ),
        log_level=os.getenv("AGENT_VADER_LOG_LEVEL", "INFO"),
        macro_analysis_cadence_minutes=_int_env(
            "AGENT_VADER_MACRO_CADENCE_MINUTES", 240
        ),
        event_scan_cadence_minutes=_int_env("AGENT_VADER_EVENT_SCAN_CADENCE_MINUTES", 30),
        event_scan_feed_urls=_csv_env(
            "AGENT_VADER_EVENT_SCAN_FEED_URLS",
            DEFAULT_EVENT_SCAN_FEED_URLS,
        ),
        event_scan_lookback_hours=_int_env("AGENT_VADER_EVENT_SCAN_LOOKBACK_HOURS", 48),
        event_scan_max_events=_int_env("AGENT_VADER_EVENT_SCAN_MAX_EVENTS", 10),
        low_noise_min_confidence=_int_env("AGENT_VADER_LOW_NOISE_MIN_CONFIDENCE", 70),
        retention_window_days=_int_env("AGENT_VADER_RETENTION_WINDOW_DAYS", 30),
    )
