from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.orchestration.scheduler import build_scheduler_orchestrator


def run_scheduler_job() -> dict:
    orchestrator = build_scheduler_orchestrator()
    return orchestrator.run_cycle()


if __name__ == "__main__":
    print(json.dumps(run_scheduler_job(), indent=2, sort_keys=True))
