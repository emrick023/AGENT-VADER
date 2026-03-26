from __future__ import annotations

from abc import ABC, abstractmethod

from app.ingestion.types import FetchResult, IndicatorDefinition


class SourceClient(ABC):
    source_name: str
    source_type: str
    source_priority: int

    @abstractmethod
    def fetch_indicator(self, definition: IndicatorDefinition) -> FetchResult:
        raise NotImplementedError
