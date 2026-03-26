## 1. One-sentence project definition
Agent Vader is a black-and-red dashboard for a single operator that delivers scheduled Fed rate-direction macro analysis and scheduled scans for major macro/event risk shifts.

## 2. Finished-state definition
Finished state is reached when a single operator can run Agent Vader in routine operation and all of the following are true: the Fed rate-direction macro analysis runs on its locked schedule and posts a dashboard output every run, the high-impact event scan runs on its locked schedule and posts a dashboard output every run, and the dashboard shows current operational status plus the latest outcomes for both processes.

## 3. Primary user type
Single operator-builder.

## 4. Main objective
Deliver the best possible economic-intelligence system for one operator, with priority on Fed rate-direction bias and major macro/event risk shifts, while preserving low noise and operational clarity.

## 5. Non-goals
- Multi-user roles, collaboration workflows, or team features.
- Trading execution, order routing, or broker integration.
- Coverage beyond Fed rate-direction bias and major macro/event risk shifts.
- Unscheduled alert expansion that increases noise.
- Feature growth that does not improve single-operator operational clarity.

## 6. Success criteria
- The dashboard is delivered in the defined black-and-red theme.
- Scheduled macro analysis for Fed rate-direction bias runs on its defined schedule and produces a dashboard output each run.
- Scheduled high-impact event scan runs on its defined schedule and produces a dashboard output each run.
- The operator can determine current system status and latest analysis/scan outcomes directly from the dashboard.
- Outputs meet the locked low-noise acceptance threshold defined before Step 2.

## 7. Step 2 operating rules lock
- Macro analysis cadence: every 240 minutes (4 hours).
- High-impact event scan cadence: every 30 minutes.
- High-impact criteria (must satisfy at least one): direct expected impact on inflation trend, labor-market stress, growth momentum, financial-stability shock with policy spillover risk, or energy/commodities supply shock with broad price pass-through.
- Low-noise acceptance threshold: publish only when confidence score is at least 70; below threshold is degraded/withheld output.
- Mandatory dashboard status indicators: `system_state`, latest ingestion status, latest analysis status, active alert count.
- Retention window for dashboard history: 30 days.
