from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from app.event_scan.service import EventArticle, EventScanService
from app.storage.db import SQLiteDB
from app.storage.repositories import IngestionRepository


class _FakeFeedClient:
    def __init__(self, payloads: dict[str, tuple[list[EventArticle], str | None]]) -> None:
        self.payloads = payloads

    def fetch_feed(
        self,
        *,
        source_name: str,
        source_url: str,
    ) -> tuple[list[EventArticle], str | None]:
        return self.payloads.get(source_name, ([], None))


def _build_repository(db_path: str) -> IngestionRepository:
    db = SQLiteDB(db_path)
    db.ensure_schema()
    return IngestionRepository(db)


def test_event_scan_classifies_high_impact_events(tmp_path) -> None:
    now = datetime(2026, 3, 26, 12, 0, tzinfo=timezone.utc)
    articles = [
        EventArticle(
            source_name="wire",
            source_url="https://example.com/rss",
            title="OPEC announces emergency oil supply cut after refinery outage",
            summary="Crude prices surge and raise inflation concerns across energy markets.",
            link="https://example.com/oil-shock",
            published_at=now - timedelta(hours=2),
        ),
        EventArticle(
            source_name="wire",
            source_url="https://example.com/rss",
            title="Sports roundup from last night",
            summary="No macro relevance.",
            link="https://example.com/sports",
            published_at=now - timedelta(hours=1),
        ),
    ]

    service = EventScanService(
        repository=_build_repository(str(tmp_path / "event_scan.db")),
        logger=logging.getLogger("test.event_scan.classify"),
        feed_sources=(("wire", "https://example.com/rss"),),
        lookback_hours=24,
        max_events=10,
        feed_client=_FakeFeedClient({"wire": (articles, None)}),
    )

    payload = service.run_scan(now=now)

    assert payload["status"] == "completed"
    assert payload["events_scanned"] == 2
    assert payload["high_impact_count"] == 1
    event = payload["high_impact_events"][0]
    assert event["category"] == "oil_supply_disruption"
    assert event["direction"] == "hawkish"
    assert event["dominant_channel"] == "oil_inflation"
    assert "energy_commodities" in event["impact_criteria"]


def test_event_scan_loads_latest_events_for_analysis(tmp_path) -> None:
    db_path = str(tmp_path / "event_scan_analysis.db")
    repository = _build_repository(db_path)
    repository.create_run(
        run_id="event-run-1",
        job_name="event_scan",
        status="running",
        started_at="2026-03-26T00:00:00+00:00",
        notes="test",
    )
    repository.complete_run(
        run_id="event-run-1",
        status="completed",
        completed_at="2026-03-26T00:01:00+00:00",
    )
    repository.insert_run_output(
        run_id="event-run-1",
        output_type="event_scan_payload",
        payload={
            "status": "completed",
            "high_impact_events": [
                {
                    "category": "banking_stress",
                    "severity": "major",
                    "direction": "dovish",
                    "dominant_channel": "growth_risk",
                    "evidence_current": True,
                    "credible": True,
                    "transmission_clear": True,
                    "resolved": False,
                    "published_at": "2026-03-24T00:00:00+00:00",
                },
                {
                    "category": "unsupported_event",
                    "severity": "major",
                },
            ],
        },
    )

    service = EventScanService(
        repository=repository,
        logger=logging.getLogger("test.event_scan.load"),
        feed_sources=(("wire", "https://example.com/rss"),),
        lookback_hours=24,
        max_events=10,
        feed_client=_FakeFeedClient({}),
    )

    events = service.load_latest_events_for_analysis(
        now=datetime(2026, 3, 26, 12, 0, tzinfo=timezone.utc)
    )

    assert len(events) == 1
    assert events[0].category == "banking_stress"
    assert events[0].severity == "major"
    assert events[0].evidence_current is False


def test_event_scan_ignores_generic_policy_readout_language(tmp_path) -> None:
    now = datetime(2026, 3, 26, 12, 0, tzinfo=timezone.utc)
    articles = [
        EventArticle(
            source_name="treasury",
            source_url="https://example.com/rss",
            title="READOUT: Financial Stability Oversight Council Meeting",
            summary=(
                "Council members, including representatives from the Commodity Futures "
                "Trading Commission, discussed process updates and committee planning."
            ),
            link="https://example.com/readout",
            published_at=now - timedelta(hours=1),
        )
    ]

    service = EventScanService(
        repository=_build_repository(str(tmp_path / "event_scan_readout.db")),
        logger=logging.getLogger("test.event_scan.readout"),
        feed_sources=(("treasury", "https://example.com/rss"),),
        lookback_hours=24,
        max_events=10,
        feed_client=_FakeFeedClient({"treasury": (articles, None)}),
    )

    payload = service.run_scan(now=now)

    assert payload["events_scanned"] == 1
    assert payload["high_impact_count"] == 0
    assert payload["ignored_event_count"] == 1


def test_event_scan_uses_word_boundary_matching_for_keywords(tmp_path) -> None:
    now = datetime(2026, 3, 26, 12, 0, tzinfo=timezone.utc)
    articles = [
        EventArticle(
            source_name="wire",
            source_url="https://example.com/rss",
            title="Soil moisture patterns change in spring",
            summary="Researchers reviewed baseline updates with no market impact.",
            link="https://example.com/soil",
            published_at=now - timedelta(hours=2),
        )
    ]

    service = EventScanService(
        repository=_build_repository(str(tmp_path / "event_scan_boundary.db")),
        logger=logging.getLogger("test.event_scan.boundary"),
        feed_sources=(("wire", "https://example.com/rss"),),
        lookback_hours=24,
        max_events=10,
        feed_client=_FakeFeedClient({"wire": (articles, None)}),
    )

    payload = service.run_scan(now=now)

    assert payload["events_scanned"] == 1
    assert payload["high_impact_count"] == 0
    assert payload["ignored_event_count"] == 1


def test_event_scan_ignores_low_signal_treasury_readout(tmp_path) -> None:
    now = datetime(2026, 3, 26, 12, 0, tzinfo=timezone.utc)
    articles = [
        EventArticle(
            source_name="treasury",
            source_url="https://public.govdelivery.com/topics/USTREAS_49/feed.rss",
            title="READOUT: Market Monitoring Meeting",
            summary="Officials discussed oil market monitoring and committee scheduling updates.",
            link="https://example.com/treasury-readout",
            published_at=now - timedelta(hours=1),
        )
    ]

    service = EventScanService(
        repository=_build_repository(str(tmp_path / "event_scan_treasury_readout.db")),
        logger=logging.getLogger("test.event_scan.treasury_readout"),
        feed_sources=(
            ("treasury", "https://public.govdelivery.com/topics/USTREAS_49/feed.rss"),
        ),
        lookback_hours=24,
        max_events=10,
        feed_client=_FakeFeedClient({"treasury": (articles, None)}),
    )

    payload = service.run_scan(now=now)

    assert payload["events_scanned"] == 1
    assert payload["high_impact_count"] == 0
    assert payload["ignored_event_count"] == 1


def test_event_scan_keeps_readout_from_non_policy_source(tmp_path) -> None:
    now = datetime(2026, 3, 26, 12, 0, tzinfo=timezone.utc)
    articles = [
        EventArticle(
            source_name="wire",
            source_url="https://example.com/rss",
            title="READOUT: Market Monitoring Meeting",
            summary="Officials discussed oil market monitoring and committee scheduling updates.",
            link="https://example.com/wire-readout",
            published_at=now - timedelta(hours=1),
        )
    ]

    service = EventScanService(
        repository=_build_repository(str(tmp_path / "event_scan_wire_readout.db")),
        logger=logging.getLogger("test.event_scan.wire_readout"),
        feed_sources=(("wire", "https://example.com/rss"),),
        lookback_hours=24,
        max_events=10,
        feed_client=_FakeFeedClient({"wire": (articles, None)}),
    )

    payload = service.run_scan(now=now)

    assert payload["events_scanned"] == 1
    assert payload["high_impact_count"] == 1
    assert payload["ignored_event_count"] == 0
    event = payload["high_impact_events"][0]
    assert event["category"] == "oil_supply_disruption"
