from __future__ import annotations

import json
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.ingestion.client_base import SourceClient
from app.ingestion.types import FetchResult, IndicatorDefinition
from app.ingestion.utils import parse_iso_date, to_float


class FredClient(SourceClient):
    source_name = "fred"
    source_type = "api"
    source_priority = 1

    def __init__(self, *, api_key: str | None, base_url: str) -> None:
        self.api_key = api_key
        self.base_url = base_url

    def fetch_indicator(self, definition: IndicatorDefinition) -> FetchResult:
        if not self.api_key:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="FRED_API_KEY is not configured",
            )

        if not definition.series_id:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="Missing series_id in indicator registry",
            )

        params = {
            "series_id": definition.series_id,
            "file_type": "json",
            "sort_order": "desc",
            "limit": "30",
        }
        params["api_key"] = self.api_key

        url = f"{self.base_url}?{urlencode(params)}"
        request = Request(url, headers={"User-Agent": "agent-vader/step3"})

        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error=f"FRED HTTP error {exc.code}: {exc.reason}",
            )
        except URLError as exc:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error=f"FRED request failed: {exc.reason}",
            )
        except (socket.timeout, TimeoutError):
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="FRED request timed out",
            )
        except json.JSONDecodeError:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="FRED returned malformed JSON",
            )

        if payload.get("error_message"):
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error=f"FRED error: {payload['error_message']}",
            )

        observations = payload.get("observations")
        if not isinstance(observations, list) or not observations:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="FRED returned no observations",
            )

        parsed_values: list[tuple] = []
        for observation in observations:
            if not isinstance(observation, dict):
                continue
            date_value = parse_iso_date(observation.get("date"))
            float_value = to_float(observation.get("value"))
            if date_value is None or float_value is None:
                continue
            parsed_values.append((date_value, float_value))

        if not parsed_values:
            return FetchResult.failure(
                indicator_name=definition.indicator_name,
                source_name=self.source_name,
                source_type=self.source_type,
                source_priority=self.source_priority,
                error="FRED observations are empty or non-numeric",
            )

        parsed_values.sort(key=lambda item: item[0], reverse=True)
        latest_date, latest_value = parsed_values[0]
        previous_value = parsed_values[1][1] if len(parsed_values) > 1 else None

        return FetchResult(
            indicator_name=definition.indicator_name,
            success=True,
            source_name=self.source_name,
            source_type=self.source_type,
            source_priority=self.source_priority,
            value=latest_value,
            value_date=latest_date,
            previous_value=previous_value,
            raw_payload={
                "series_id": definition.series_id,
                "observation_count": len(observations),
            },
        )
