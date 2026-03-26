from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class EventInput:
    category: str
    severity: str
    direction: str | None = None
    dominant_channel: str | None = None
    evidence_current: bool = True
    credible: bool = True
    transmission_clear: bool = True
    resolved: bool = False


@dataclass
class IndicatorBreakdown:
    indicator_name: str
    bucket_name: str
    is_mandatory: bool
    configured_weight: float
    effective_weight: float
    direction_signal: float
    contribution: float
    is_missing: bool
    is_stale: bool
    freshness_label: str
    used_fallback: bool
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BucketBreakdown:
    bucket_name: str
    bucket_weight: float
    coverage_ratio: float
    weak_bucket: bool
    directional_score: float
    weighted_contribution: float
    mandatory_missing_count: int
    mandatory_stale_count: int
    optional_missing_count: int
    optional_stale_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoreComputation:
    run_id: str
    pre_event_macro_score: float
    event_adjustment_total: float
    final_score: float
    final_bias: str
    confidence_score: int
    reliability_label: str
    low_reliability_flag: bool
    hard_override_used: bool
    used_fallback: bool
    missing_mandatory_count: int
    stale_mandatory_count: int
    summary_text: str
    bucket_breakdown: list[BucketBreakdown] = field(default_factory=list)
    indicator_breakdown: list[IndicatorBreakdown] = field(default_factory=list)
    dashboard_payload_json: dict[str, Any] = field(default_factory=dict)
    machine_output_json: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["bucket_breakdown"] = [item.to_dict() for item in self.bucket_breakdown]
        payload["indicator_breakdown"] = [item.to_dict() for item in self.indicator_breakdown]
        return payload
