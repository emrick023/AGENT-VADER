from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config.settings import Settings, get_settings
from app.ingestion.service import build_ingestion_service


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Agent Vader ingestion pipeline")
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument("--indicator", help="Run ingestion for one indicator")
    selector.add_argument("--bucket", help="Run ingestion for one bucket")
    parser.add_argument(
        "--as-of-date",
        help="Override as-of date in YYYY-MM-DD format",
    )
    parser.add_argument(
        "--db-path",
        help="Override SQLite database path",
    )
    parser.add_argument(
        "--skip-schema-check",
        action="store_true",
        help="Skip ensure_schema call if DB is already prepared",
    )
    return parser


def _resolve_settings(args: argparse.Namespace) -> Settings:
    base = get_settings()
    if not args.db_path:
        return base
    return Settings(
        db_path=args.db_path,
        fred_api_key=base.fred_api_key,
        fred_base_url=base.fred_base_url,
        log_level=base.log_level,
        macro_analysis_cadence_minutes=base.macro_analysis_cadence_minutes,
        event_scan_cadence_minutes=base.event_scan_cadence_minutes,
        event_scan_feed_urls=base.event_scan_feed_urls,
        event_scan_lookback_hours=base.event_scan_lookback_hours,
        event_scan_max_events=base.event_scan_max_events,
        low_noise_min_confidence=base.low_noise_min_confidence,
        retention_window_days=base.retention_window_days,
    )


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    settings = _resolve_settings(args)

    try:
        parsed_as_of_date = date.fromisoformat(args.as_of_date) if args.as_of_date else None
    except ValueError:
        parser.error("Invalid --as-of-date format. Use YYYY-MM-DD.")

    service = build_ingestion_service(
        settings=settings,
        ensure_schema=not args.skip_schema_check,
    )

    try:
        if args.indicator:
            result = service.run_indicator(args.indicator, as_of_date=parsed_as_of_date)
        elif args.bucket:
            result = service.run_bucket(args.bucket, as_of_date=parsed_as_of_date)
        else:
            result = service.run_all(as_of_date=parsed_as_of_date)
    except KeyError as exc:
        parser.error(str(exc))
    except ValueError as exc:
        parser.error(str(exc))

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
