from __future__ import annotations

from app.ingestion.client_base import SourceClient
from app.ingestion.types import FetchResult, IndicatorDefinition


class PublisherClient(SourceClient):
    source_name = "publisher"
    source_type = "publisher"
    source_priority = 2

    def fetch_indicator(self, definition: IndicatorDefinition) -> FetchResult:
        publisher = definition.fallback_source
        if not publisher:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="No fallback source configured",
            )

        handler = {
            "bls": self._fetch_from_bls,
            "bea": self._fetch_from_bea,
            "eia": self._fetch_from_eia,
            "dol": self._fetch_from_dol,
            "treasury": self._fetch_from_treasury,
            "census": self._fetch_from_census,
            "federal_reserve": self._fetch_from_federal_reserve,
            "ism": self._fetch_from_ism,
            "conference_board": self._fetch_from_conference_board,
        }.get(publisher)

        if handler is None:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=publisher,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error=f"Fallback source handler not implemented for '{publisher}'",
            )

        return handler(definition)

    def _todo_failure(self, definition: IndicatorDefinition, publisher: str) -> FetchResult:
        return FetchResult.failure(
            indicator_name=definition.indicator_name,
            source_name=publisher,
            source_type=self.source_type,
            source_priority=self.source_priority,
            error=(
                f"Publisher fallback '{publisher}' is wired but not implemented yet "
                "(TODO: add structured endpoint connector)"
            ),
        )

    def _fetch_from_bls(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "bls")

    def _fetch_from_bea(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "bea")

    def _fetch_from_eia(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "eia")

    def _fetch_from_dol(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "dol")

    def _fetch_from_treasury(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "treasury")

    def _fetch_from_census(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "census")

    def _fetch_from_federal_reserve(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "federal_reserve")

    def _fetch_from_ism(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "ism")

    def _fetch_from_conference_board(self, definition: IndicatorDefinition) -> FetchResult:
        return self._todo_failure(definition, "conference_board")
