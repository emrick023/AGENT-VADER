from __future__ import annotations

import logging
import re
import socket
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from app.config.settings import Settings, get_settings
from app.models.scoring_models import EventInput
from app.storage.repositories import IngestionRepository

CRITERIA_KEYWORDS = {
    "inflation_trend": (
        "inflation",
        "price pressure",
        "price spike",
        "consumer prices",
        "producer prices",
        "cost surge",
        "sticky prices",
    ),
    "labor_market_stress": (
        "layoff",
        "jobless",
        "unemployment",
        "labor strike",
        "wage shock",
        "hiring freeze",
    ),
    "growth_momentum": (
        "recession",
        "contraction",
        "slowdown",
        "manufacturing slump",
        "demand shock",
    ),
    "financial_stability": (
        "bank failure",
        "liquidity stress",
        "credit crunch",
        "funding stress",
        "contagion",
        "bank run",
        "deposit flight",
        "debt default",
        "sovereign default",
    ),
    "energy_commodities": (
        "oil",
        "crude",
        "opec",
        "pipeline",
        "refinery",
        "natural gas",
        "shipping lane",
    ),
}

CATEGORY_KEYWORDS = {
    "war_escalation": (
        "war",
        "missile",
        "attack",
        "invasion",
        "military escalation",
        "ceasefire collapse",
    ),
    "oil_supply_disruption": (
        "oil supply",
        "opec",
        "refinery outage",
        "pipeline outage",
        "crude disruption",
        "energy supply disruption",
    ),
    "banking_stress": (
        "bank failure",
        "deposit flight",
        "liquidity stress",
        "funding squeeze",
        "credit crunch",
    ),
    "tariff_sanctions_shock": (
        "tariff",
        "sanction",
        "export control",
        "trade restriction",
        "trade war",
    ),
    "major_central_bank_surprise": (
        "fomc",
        "fed decision",
        "rate decision",
        "emergency rate",
        "central bank surprise",
    ),
    "shipping_disruption": (
        "shipping disruption",
        "port closure",
        "container rates",
        "red sea",
        "suez",
        "freight disruption",
    ),
    "recession_risk_event": (
        "recession risk",
        "economic contraction",
        "growth scare",
        "hard landing",
        "sharp slowdown",
        "demand collapse",
    ),
}

STRONG_SEVERITY_TERMS = (
    "emergency",
    "collapse",
    "shock",
    "surge",
    "spike",
    "shutdown",
    "severe",
    "critical",
)

MODERATE_SEVERITY_TERMS = (
    "risk",
    "warning",
    "pressure",
    "concern",
    "volatility",
    "slowdown",
    "tightening",
)

HAWKISH_SURPRISE_TERMS = (
    "rate hike",
    "unexpected hike",
    "higher for longer",
    "tightening",
    "inflation risk",
)

DOVISH_SURPRISE_TERMS = (
    "rate cut",
    "unexpected cut",
    "easing",
    "policy support",
    "growth concern",
)

RESOLVED_TERMS = (
    "ceasefire",
    "resolved",
    "agreement reached",
    "restored",
    "reopened",
)

ROUTINE_POLICY_SOURCE_MARKERS = (
    "treasury",
    "govdelivery",
)

ROUTINE_HEADLINE_TERMS = (
    "readout",
    "statement",
)

ROUTINE_OVERRIDE_TERMS = (
    "emergency",
    "attack",
    "invasion",
    "bank failure",
    "bank run",
    "deposit flight",
    "liquidity stress",
    "credit crunch",
    "funding stress",
    "debt default",
    "sovereign default",
    "oil supply",
    "pipeline outage",
    "refinery outage",
    "crude disruption",
    "shipping disruption",
    "rate cut",
    "rate hike",
    "unexpected cut",
    "unexpected hike",
    "tariff",
    "sanction",
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTISPACE_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class EventArticle:
    source_name: str
    source_url: str
    title: str
    summary: str
    link: str
    published_at: datetime | None


class _FeedClientLike(Protocol):
    def fetch_feed(
        self,
        *,
        source_name: str,
        source_url: str,
    ) -> tuple[list[EventArticle], str | None]: ...


class RSSFeedClient:
    def fetch_feed(
        self,
        *,
        source_name: str,
        source_url: str,
    ) -> tuple[list[EventArticle], str | None]:
        request = Request(source_url, headers={"User-Agent": "agent-vader/event-scan"})

        try:
            with urlopen(request, timeout=15) as response:
                payload = response.read()
        except HTTPError as exc:
            return [], f"HTTP error {exc.code}: {exc.reason}"
        except URLError as exc:
            return [], f"request failed: {exc.reason}"
        except (socket.timeout, TimeoutError):
            return [], "request timed out"

        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            return [], f"malformed feed payload: {exc}"

        return self._parse_entries(
            root=root,
            source_name=source_name,
            source_url=source_url,
        ), None

    def _parse_entries(
        self,
        *,
        root: ET.Element,
        source_name: str,
        source_url: str,
    ) -> list[EventArticle]:
        articles: list[EventArticle] = []

        for node in root.iter():
            node_tag = _local_tag(node.tag)
            if node_tag not in {"item", "entry"}:
                continue

            title = _first_child_text(node, {"title"})
            summary = _first_child_text(node, {"description", "summary", "content", "encoded"})
            published_text = _first_child_text(node, {"pubDate", "published", "updated", "date"})
            link = _extract_link(node)

            if not title and not summary:
                continue

            articles.append(
                EventArticle(
                    source_name=source_name,
                    source_url=source_url,
                    title=title or "(untitled)",
                    summary=summary or "",
                    link=link or source_url,
                    published_at=_parse_timestamp(published_text),
                )
            )

        return articles


class EventScanService:
    def __init__(
        self,
        *,
        repository: IngestionRepository,
        logger: logging.Logger,
        feed_sources: tuple[tuple[str, str], ...],
        lookback_hours: int,
        max_events: int,
        feed_client: _FeedClientLike | None = None,
    ) -> None:
        self.repository = repository
        self.logger = logger
        self.feed_sources = feed_sources
        self.lookback_hours = max(1, lookback_hours)
        self.max_events = max(1, max_events)
        self.feed_client = feed_client or RSSFeedClient()

    def run_scan(self, *, now: datetime | None = None) -> dict:
        scan_time = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
        cutoff = scan_time - timedelta(hours=self.lookback_hours)

        source_status: list[dict] = []
        all_articles: list[EventArticle] = []

        for source_name, source_url in self.feed_sources:
            articles, error = self.feed_client.fetch_feed(
                source_name=source_name,
                source_url=source_url,
            )
            recent_articles: list[EventArticle] = []
            stale_filtered = 0

            for article in articles:
                if article.published_at and article.published_at < cutoff:
                    stale_filtered += 1
                    continue
                recent_articles.append(article)

            source_status.append(
                {
                    "source_name": source_name,
                    "source_url": source_url,
                    "items_read": len(articles),
                    "items_in_window": len(recent_articles),
                    "items_outside_window": stale_filtered,
                    "error": error,
                }
            )
            all_articles.extend(recent_articles)

        deduplicated = self._deduplicate_articles(all_articles)
        criteria_hit_counts = {key: 0 for key in CRITERIA_KEYWORDS}
        high_impact_events: list[dict] = []
        ignored = 0

        for article in self._sort_articles(deduplicated):
            classified = self._classify_article(article=article, scan_time=scan_time, cutoff=cutoff)
            if classified is None:
                ignored += 1
                continue

            event_payload, criteria_hits = classified
            high_impact_events.append(event_payload)
            for criterion in criteria_hits:
                criteria_hit_counts[criterion] += 1

            if len(high_impact_events) >= self.max_events:
                break

        has_source_errors = any(item["error"] for item in source_status)
        status = "completed_with_warnings" if has_source_errors else "completed"
        if not deduplicated and has_source_errors:
            message = "Event scan completed with no readable source items."
        elif not deduplicated:
            message = "Event scan completed with no source items."
        elif has_source_errors:
            message = "Event scan completed with source warnings."
        else:
            message = "Event scan completed."

        return {
            "status": status,
            "message": message,
            "scanned_at": scan_time.isoformat(timespec="seconds"),
            "lookback_hours": self.lookback_hours,
            "events_scanned": len(deduplicated),
            "high_impact_count": len(high_impact_events),
            "ignored_event_count": ignored,
            "criteria_hit_counts": criteria_hit_counts,
            "high_impact_events": high_impact_events,
            "sources": source_status,
        }

    def load_latest_events_for_analysis(self, *, now: datetime | None = None) -> list[EventInput]:
        scan_time = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
        latest = self.repository.get_latest_run_output(output_type="event_scan_payload")
        if not latest:
            return []

        payload = latest.get("payload")
        if not isinstance(payload, dict):
            return []

        high_impact_events = payload.get("high_impact_events")
        if not isinstance(high_impact_events, list):
            return []

        result: list[EventInput] = []
        for item in high_impact_events:
            event_input = self._event_input_from_payload(event=item, now=scan_time)
            if event_input is not None:
                result.append(event_input)
        return result

    def _event_input_from_payload(
        self,
        *,
        event: dict,
        now: datetime,
    ) -> EventInput | None:
        if not isinstance(event, dict):
            return None

        category = _optional_str(event.get("category"))
        severity = _optional_str(event.get("severity"))
        if not category or not severity or category not in CATEGORY_KEYWORDS:
            return None

        evidence_current = _as_bool(event.get("evidence_current"), default=True)
        published_at = _parse_timestamp(_optional_str(event.get("published_at")))
        if published_at and now - published_at > timedelta(hours=self.lookback_hours):
            evidence_current = False

        return EventInput(
            category=category,
            severity=severity,
            direction=_optional_str(event.get("direction")),
            dominant_channel=_optional_str(event.get("dominant_channel")),
            evidence_current=evidence_current,
            credible=_as_bool(event.get("credible"), default=True),
            transmission_clear=_as_bool(event.get("transmission_clear"), default=True),
            resolved=_as_bool(event.get("resolved"), default=False),
        )

    def _classify_article(
        self,
        *,
        article: EventArticle,
        scan_time: datetime,
        cutoff: datetime,
    ) -> tuple[dict, set[str]] | None:
        text = f"{article.title} {article.summary}".lower()
        criteria_hits = self._criteria_hits(text)
        if not criteria_hits:
            return None

        category = self._pick_category(text=text, criteria_hits=criteria_hits)
        if not category:
            return None

        if self._is_low_signal_routine_official_update(
            article=article,
            text=text,
            category=category,
            criteria_hits=criteria_hits,
        ):
            return None

        direction, dominant_channel = self._resolve_direction_and_channel(
            category=category,
            text=text,
            criteria_hits=criteria_hits,
        )
        event_payload = {
            "category": category,
            "severity": self._classify_severity(text=text, criteria_hits=criteria_hits),
            "direction": direction,
            "dominant_channel": dominant_channel,
            "evidence_current": bool(article.published_at and article.published_at >= cutoff),
            "credible": True,
            "transmission_clear": True,
            "resolved": _token_hits(text, RESOLVED_TERMS) > 0,
            "headline": article.title,
            "summary": article.summary,
            "source_name": article.source_name,
            "source_url": article.source_url,
            "url": article.link,
            "published_at": article.published_at.isoformat(timespec="seconds")
            if article.published_at
            else None,
            "detected_at": scan_time.isoformat(timespec="seconds"),
            "impact_criteria": sorted(criteria_hits),
        }
        return event_payload, criteria_hits

    def _is_low_signal_routine_official_update(
        self,
        *,
        article: EventArticle,
        text: str,
        category: str,
        criteria_hits: set[str],
    ) -> bool:
        source_context = f"{article.source_name} {article.source_url}".lower()
        if not any(marker in source_context for marker in ROUTINE_POLICY_SOURCE_MARKERS):
            return False

        if _token_hits(article.title, ROUTINE_HEADLINE_TERMS) == 0:
            return False

        if category in {"war_escalation", "major_central_bank_surprise"}:
            return False

        if _token_hits(text, ROUTINE_OVERRIDE_TERMS) > 0:
            return False

        return len(criteria_hits) <= 1

    def _criteria_hits(self, text: str) -> set[str]:
        hits: set[str] = set()
        for criterion, keywords in CRITERIA_KEYWORDS.items():
            if _token_hits(text, keywords) > 0:
                hits.add(criterion)
        return hits

    def _pick_category(self, *, text: str, criteria_hits: set[str]) -> str | None:
        best_category = None
        best_score = 0

        for category, keywords in CATEGORY_KEYWORDS.items():
            score = _token_hits(text, keywords)
            if score > best_score:
                best_score = score
                best_category = category

        if best_category and best_score > 0:
            return best_category

        if "energy_commodities" in criteria_hits:
            return "oil_supply_disruption"
        if "financial_stability" in criteria_hits:
            return "banking_stress"
        if "growth_momentum" in criteria_hits or "labor_market_stress" in criteria_hits:
            return "recession_risk_event"
        if "inflation_trend" in criteria_hits:
            return "tariff_sanctions_shock"
        return None

    def _classify_severity(self, *, text: str, criteria_hits: set[str]) -> str:
        score = len(criteria_hits) * 2
        score += _token_hits(text, STRONG_SEVERITY_TERMS) * 2
        score += _token_hits(text, MODERATE_SEVERITY_TERMS)

        if score >= 7:
            return "major"
        if score >= 4:
            return "moderate"
        return "minor"

    def _resolve_direction_and_channel(
        self,
        *,
        category: str,
        text: str,
        criteria_hits: set[str],
    ) -> tuple[str | None, str | None]:
        if category == "oil_supply_disruption":
            return "hawkish", "oil_inflation"
        if category == "banking_stress":
            return "dovish", "growth_risk"
        if category == "recession_risk_event":
            return "dovish", "growth_risk"

        if category == "war_escalation":
            if "energy_commodities" in criteria_hits or _token_hits(text, ("oil", "energy", "crude")) > 0:
                return "hawkish", "oil_inflation"
            return "dovish", "growth_risk"

        if category == "tariff_sanctions_shock":
            if _token_hits(text, ("demand collapse", "growth shock", "deep slowdown")) > 0:
                return "dovish", "growth_disinflationary"
            return "hawkish", "inflationary"

        if category == "shipping_disruption":
            if _token_hits(text, ("demand collapse", "orders plunge", "trade collapse")) > 0:
                return "dovish", "demand_collapse"
            return "hawkish", "inflation_supply"

        if category == "major_central_bank_surprise":
            hawkish_hits = _token_hits(text, HAWKISH_SURPRISE_TERMS)
            dovish_hits = _token_hits(text, DOVISH_SURPRISE_TERMS)
            if hawkish_hits > dovish_hits:
                return "hawkish", None
            if dovish_hits > hawkish_hits:
                return "dovish", None
            return None, None

        if "inflation_trend" in criteria_hits or "energy_commodities" in criteria_hits:
            return "hawkish", "inflationary"
        if "financial_stability" in criteria_hits or "growth_momentum" in criteria_hits:
            return "dovish", "growth_risk"
        return None, None

    def _deduplicate_articles(self, articles: list[EventArticle]) -> list[EventArticle]:
        deduped: list[EventArticle] = []
        seen: set[str] = set()

        for article in articles:
            link_key = article.link.strip().lower()
            title_key = article.title.strip().lower()
            key = link_key or title_key
            if not key or key in seen:
                continue
            seen.add(key)
            deduped.append(article)

        return deduped

    def _sort_articles(self, articles: list[EventArticle]) -> list[EventArticle]:
        floor = datetime.min.replace(tzinfo=timezone.utc)
        return sorted(
            articles,
            key=lambda item: item.published_at or floor,
            reverse=True,
        )


def _token_hits(text: str, keywords: tuple[str, ...]) -> int:
    normalized_text = _normalize_match_text(text)
    if not normalized_text:
        return 0

    padded_text = f" {normalized_text} "
    hits = 0
    for keyword in keywords:
        normalized_keyword = _normalize_match_text(keyword)
        if not normalized_keyword:
            continue
        if f" {normalized_keyword} " in padded_text:
            hits += 1
    return hits


def _normalize_match_text(value: str) -> str:
    lowered = value.lower()
    alnum_spaced = _NON_ALNUM_RE.sub(" ", lowered)
    return _MULTISPACE_RE.sub(" ", alnum_spaced).strip()


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _first_child_text(node: ET.Element, names: set[str]) -> str | None:
    for child in list(node):
        if _local_tag(child.tag) not in names:
            continue
        cleaned = _clean_text(child.text)
        if cleaned:
            return cleaned
    return None


def _extract_link(node: ET.Element) -> str:
    for child in list(node):
        if _local_tag(child.tag) != "link":
            continue
        href = child.attrib.get("href")
        if href:
            return href.strip()
        cleaned = _clean_text(child.text)
        if cleaned:
            return cleaned
    return ""


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    normalized = unescape(value)
    normalized = _HTML_TAG_RE.sub(" ", normalized)
    normalized = _MULTISPACE_RE.sub(" ", normalized)
    return normalized.strip()


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = value.strip()
    if not candidate:
        return None

    try:
        parsed = parsedate_to_datetime(candidate)
    except (TypeError, ValueError, IndexError):
        parsed = None

    if parsed is None:
        normalized = candidate.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError:
            return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _as_bool(value: object, *, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "y"}:
            return True
        if normalized in {"false", "0", "no", "n"}:
            return False
    return default


def _derive_source_name(url: str, index: int) -> str:
    parsed = urlparse(url)
    netloc = parsed.netloc.lower().replace(".", "_")
    tail = parsed.path.strip("/").split("/")[-1].replace(".", "_") if parsed.path else ""
    if netloc and tail:
        return f"{netloc}_{tail}"
    if netloc:
        return netloc
    return f"event_feed_{index}"


def _configure_logger(level: str) -> logging.Logger:
    logger = logging.getLogger("agent_vader.event_scan")
    if not logger.handlers:
        logging.basicConfig(
            level=getattr(logging, level.upper(), logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


def build_event_scan_service(
    *,
    repository: IngestionRepository,
    settings: Settings | None = None,
    logger: logging.Logger | None = None,
) -> EventScanService:
    loaded_settings = settings or get_settings()
    loaded_logger = logger or _configure_logger(loaded_settings.log_level)
    feed_sources = tuple(
        (source_name, source_url)
        for index, source_url in enumerate(loaded_settings.event_scan_feed_urls, start=1)
        for source_name in [_derive_source_name(source_url, index)]
    )

    return EventScanService(
        repository=repository,
        logger=loaded_logger,
        feed_sources=feed_sources,
        lookback_hours=loaded_settings.event_scan_lookback_hours,
        max_events=loaded_settings.event_scan_max_events,
    )
