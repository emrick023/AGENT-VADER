# Project Intent Gaps

The core intent is clear and strong, but the current implementation is still mostly a backend foundation. The biggest gaps are around operator-facing delivery (dashboard), automated routine operation (scheduling/orchestration), and full event-scan capability.

## Gap list

- The intended operator dashboard experience is not yet implemented.
- Scheduled, locked-cadence execution is not yet in place for routine operation.
- The end-to-end flow is not yet unified from ingestion to analysis to operator output.
- High-impact event scanning is not yet implemented as an automated input pipeline.
- Operator status and "latest outcomes" views are not exposed as product-level endpoints.
- Low-noise acceptance rules are partially implied but not yet formalized as explicit product gates.
- Fallback data-source connectors are defined but mostly placeholders, reducing resilience.

## Detailed actions to bridge gaps

1) Build the operator dashboard surface
- Define the operator-facing dashboard pages and widgets for current status, latest macro bias, latest event scan outcome, and reliability cues.
- Implement a dedicated presentation layer that consumes persisted outputs (`run_outputs`, `system_alerts`, and run status) and renders them consistently.
- Add the visual identity called out in the project definition (black-and-red theme) and keep the experience focused on one operator workflow.
- Reference points: `docs/step-1-project-definition.md`, `app/storage/db.py` (`run_outputs`, `system_alerts`), and outputs produced by `app/analysis/scoring_engine.py`.

2) Establish true scheduled operations
- Introduce a scheduler/orchestrator that runs ingestion and analysis on locked cadences, not manual invocation.
- Separate cadence policies for macro analysis and event scanning, and make these policies configurable but controlled.
- Persist schedule execution metadata so the operator can see whether the system is on time, delayed, or failed.
- Reference points: `jobs/ingestion_job.py`, `scripts/run_ingestion.py`, `app/ingestion/service.py`.

3) Create an end-to-end orchestration path
- Add a workflow that automatically links: ingest latest data -> run scoring -> persist outputs -> expose latest result for dashboard use.
- Ensure each run has a clear lineage from source ingestion run to analysis run so operator trust is preserved.
- Add a single "latest system state" view that combines health, freshness, current bias, reliability, and active alerts.
- Reference points: `IngestionService` in `app/ingestion/service.py`, `ScoringEngine.analyze_run` in `app/analysis/scoring_engine.py`, and repository methods in `app/storage/repositories.py`.

4) Implement high-impact event scan ingestion
- Build a structured pipeline that discovers, classifies, and stores high-impact events before analysis runs.
- Replace manual event input dependence with persisted event records that analysis can consume automatically.
- Lock clear criteria for what counts as high-impact so event usage is consistent and low-noise.
- Reference points: `EventInput` in `app/models/scoring_models.py`, `apply_event_overrides` in `app/analysis/event_override_engine.py`, and open-definition items in `docs/step-1-project-definition.md`.

5) Evolve API from debug utilities to operator product endpoints
- Add product endpoints for latest macro view, latest event-scan view, current operational status, and recent run history.
- Keep debug endpoints but separate them from operator-facing endpoints.
- Make endpoint responses directly usable by the dashboard with stable response contracts.
- Reference points: `app/main.py` and stored artifacts managed through `app/storage/repositories.py`.

6) Formalize low-noise acceptance and reliability policy
- Define explicit acceptance thresholds for when outputs are considered publishable versus degraded.
- Encode policy-level gates that can suppress or clearly downgrade noisy/weak outputs.
- Reflect these rules consistently in summaries, status flags, and dashboard labels.
- Reference points: confidence and labeling logic in `app/analysis/confidence_engine.py`, `app/analysis/bias_mapper.py`, and `app/analysis/summary_builder.py`.

7) Complete fallback-source resilience
- Implement the real publisher connectors currently stubbed out so fallback is operational, not mostly symbolic.
- Add readiness checks and operator-visible source health indicators to reduce uncertainty during source outages.
- Track fallback usage trends so recurring primary-source fragility is visible and actionable.
- Reference points: `PublisherClient` in `app/ingestion/publisher_client.py`, fallback flow in `IngestionService._process_indicator` (`app/ingestion/service.py`).

8) Clarify retention and historical operator context
- Define how much historical output should be retained and presented for quick operator comparison.
- Add simple trend/history views for recent bias shifts, confidence drift, and recurring alerts.
- Ensure retention behavior matches the project-definition requirement for operational clarity over time.
- Reference points: open question in `docs/step-1-project-definition.md` and persisted run/output tables in `app/storage/db.py`.
