from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.ingestion.service import build_ingestion_service


def run_ingestion_job() -> dict:
    service = build_ingestion_service()
    return service.run_all()


if __name__ == "__main__":
    print(json.dumps(run_ingestion_job(), indent=2, sort_keys=True))
