from __future__ import annotations

from datetime import date, datetime, timezone


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def to_float(value: str | float | int | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    stripped = value.strip()
    if not stripped or stripped == ".":
        return None
    try:
        return float(stripped)
    except ValueError:
        return None


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
