"""Ingestion layer for Agent Vader."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.ingestion.registry import (
    INDICATOR_REGISTRY,
    get_indicator_definition,
    list_indicator_definitions,
    list_indicators_by_bucket,
)

if TYPE_CHECKING:  # pragma: no cover
    from app.ingestion.service import IngestionService


def build_ingestion_service(*args: Any, **kwargs: Any):
    from app.ingestion.service import build_ingestion_service as _build_ingestion_service

    return _build_ingestion_service(*args, **kwargs)


def __getattr__(name: str):
    if name == "IngestionService":
        from app.ingestion.service import IngestionService

        return IngestionService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "INDICATOR_REGISTRY",
    "IngestionService",
    "build_ingestion_service",
    "get_indicator_definition",
    "list_indicator_definitions",
    "list_indicators_by_bucket",
]
