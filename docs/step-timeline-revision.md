# Step Timeline Revision (Current: Step 5)

This revision aligns the project timeline to actual implementation state, fixes step-order confusion, and confirms the current build has no test-detected runtime errors.

## Revised step map

### Step 1 - Project definition
- Linked block: Intent and scope lock.
- Status: Complete, with explicit open questions still documented.
- Evidence: `docs/step-1-project-definition.md`.
- Notes: Vision, non-goals, and success criteria are clear and stable.

### Step 2 - Operating-rule lock
- Linked block: Cadence, noise policy, and operator rules.
- Status: Complete.
- Evidence: Locked rule set in `docs/step-1-project-definition.md` section 7 and operator-facing contract at `/operator/policy` in `app/main.py`.

### Step 3 - Data ingestion foundation
- Linked block: Source ingestion, fallback path, freshness, normalization, persistence.
- Status: Implemented and tested.
- Evidence: `app/ingestion/service.py`, `app/ingestion/fred_client.py`, `app/ingestion/normalizer.py`, `app/ingestion/freshness.py`, `app/storage/repositories.py`, `tests/test_service_fallback.py`.

### Step 4 - Scoring and reliability engine
- Linked block: Macro bias computation and confidence/reliability logic.
- Status: Implemented and tested.
- Evidence: `app/analysis/scoring_engine.py`, `app/analysis/confidence_engine.py`, `app/analysis/event_override_engine.py`, `app/analysis/mixed_signal_rules.py`, `tests/test_scoring_engine.py`, `tests/test_confidence_engine.py`.

### Step 5 - Integration and operator-readiness
- Linked block: End-to-end run orchestration and operator delivery.
- Status: In progress.
- Already done:
  - API service shell and debug ingestion endpoints in `app/main.py`.
  - CLI/job entry points in `scripts/run_ingestion.py` and `jobs/ingestion_job.py`.
  - Run outputs persisted in `run_outputs` via `app/storage/repositories.py`.
- Still required to close Step 5:
  - Locked scheduled execution for both macro analysis and event scan.
  - Product-facing endpoints for latest operator outcomes and status.
  - Automated event-scan ingestion path feeding analysis without manual event injection.
  - Dashboard integration using stable, non-debug contracts.

## Timeline issues fixed

- Confirmed that Step 3 and Step 4 implementation advanced before Step 2 was fully locked.
- Corrected interpretation: current work is Step 5 integration, with a Step 2 lock catch-up needed.
- Clarified that this is not a rollback: foundation is solid; ordering needs completion discipline.

## Error confirmation

- Test check completed successfully: `python3 -m pytest`.
- Result: 27 tests collected, 27 passed, 0 failed.
- Conclusion: no current test-detected implementation errors.

## Where to pick back up

1. Continue Step 5 by wiring schedule orchestration for both macro and event-scan runs. (Implemented: `app/orchestration/scheduler.py`, `scripts/run_scheduler_cycle.py`, `jobs/scheduler_job.py`)
2. Connect operator dashboard views to stable outputs and status signals.
3. Implement automated event-scan ingestion flow feeding analysis without manual event injection.
