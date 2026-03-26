from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from enum import Enum
from typing import Any


class Cadence(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


class ValueKind(str, Enum):
    PERCENTAGE = "percentage"
    INDEX = "index"
    LEVEL = "level"
    SPREAD = "spread"
    CHANGE_BASED = "change_based"


@dataclass(frozen=True)
class IndicatorDefinition:
    indicator_name: str
    bucket_name: str
    is_mandatory: bool
    preferred_source: str
    fallback_source: str | None
    series_id: str | None
    cadence: Cadence
    freshness_threshold_days: int
    comparison_basis: str | None
    transform_notes: str | None
    value_kind: ValueKind

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["cadence"] = self.cadence.value
        payload["value_kind"] = self.value_kind.value
        return payload


@dataclass
class FetchResult:
    indicator_name: str
    success: bool
    source_name: str
    source_type: str
    source_priority: int
    value: float | None = None
    value_date: date | None = None
    previous_value: float | None = None
    raw_payload: dict[str, Any] | None = None
    error: str | None = None

    @classmethod
    def failure(
        cls,
        *,
        indicator_name: str,
        source_name: str,
        source_type: str,
        source_priority: int,
        error: str,
    ) -> "FetchResult":
        return cls(
            indicator_name=indicator_name,
            success=False,
            source_name=source_name,
            source_type=source_type,
            source_priority=source_priority,
            error=error,
        )


@dataclass(frozen=True)
class FreshnessResult:
    indicator_freshness: str
    source_freshness: str
    dashboard_freshness: str
    age_days: int | None
    is_missing: bool
    is_stale: bool
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedIndicatorRecord:
    indicator_name: str
    bucket_name: str
    value_raw: float | None
    value_normalized: float | None
    value_date: date | None
    source_name: str
    source_type: str
    source_priority: int
    used_fallback: bool
    is_missing: bool
    is_stale: bool
    freshness_label: str
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["value_date"] = self.value_date.isoformat() if self.value_date else None
        return payload
