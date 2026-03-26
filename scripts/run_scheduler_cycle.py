from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config.settings import Settings, get_settings
from app.orchestration.scheduler import build_scheduler_orchestrator


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one Agent Vader scheduler cycle")
    parser.add_argument(
        "--db-path",
        help="Override SQLite database path",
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

    orchestrator = build_scheduler_orchestrator(settings=settings)
    result = orchestrator.run_cycle()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
