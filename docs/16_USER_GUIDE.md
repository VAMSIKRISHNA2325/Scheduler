# 16 — User Guide

## What the application does

The application helps a factory team maintain scheduling inputs, release immutable order snapshots,
compare dispatching rules with human-centric CP-SAT schedules, publish a plan, recover after a
disruption and simulate uncertain execution. FastAPI owns all operational data; Supabase is used only
for identity/session handling in the browser and PostgreSQL/Auth infrastructure behind the backend.

The public Vercel aliases currently demonstrate successful builds and fail-closed configuration.
Use the local Supabase workflow for the complete demo until the hosted credentials and migration
approval in `docs/14_DEPLOYMENT_RECORD.md` are supplied.

## Roles

- Admin: all planner capabilities plus memberships/settings and audit access.
- Planner: create/edit master data, release orders, import, schedule, publish, disrupt, repair,
  simulate and export.
- Viewer: read schedules, disruption/simulation evidence and exports; mutation controls are absent or
  disabled, and the API independently rejects mutation attempts.
- Access pending: authenticated identity without an active factory membership; no operational data.

Roles are loaded from `factory_members` by FastAPI. A role shown in the browser is never the security
authority.

## Start the local system

Follow the root `README.md`. In summary:

1. start/reset Supabase from `backend/` with the pinned CLI;
2. enable the explicit local seed/bootstrap gates and create the admin/planner/viewer demo users;
3. start FastAPI on port 8000;
4. copy only local public Auth values into `frontend/.env.local` and start Next.js on port 3000;
5. sign in with a demo account supplied through environment variables. Passwords are never committed
   or printed by the application.

The deterministic seed creates six machines, ten anonymized workers, five product routings and 30
released orders. Dates are labelled demonstration data.

## Main navigation

- Dashboard: readiness, recent schedules and operational entry points.
- Master data: machines, workers, skills, products/routings and calendars/exceptions.
- Orders: draft/released orders, immutable release snapshot and version-aware edits.
- Imports: preview validation without mutation, then explicit atomic commit.
- Schedules: run history, six-step schedule studio, comparison and accepted-run details.
- Disruptions: event capture, affected-set preview, recovery comparison and simulation evidence.
- Experiments: offline-research guidance and provenance, not a large Vercel compute endpoint.
- Audit: admin-only bounded event list.
- Settings: session/factory/application information and safe administrative guidance.

## Prepare scheduling data

1. Confirm calendars and exceptions before resources. Intervals are half-open: an interval ending at
   10:00 does not overlap one beginning at 10:00.
2. Add machines and workers with stable factory-unique codes. Worker skill levels and risk/capacity
   values must remain in the displayed bounds.
3. Create a product and routing. Every operation needs at least one machine option and a qualified
   worker candidate.
4. Create an order, review dates/priority/quantity, then release it. Release stores an immutable
   routing snapshot; later product edits do not rewrite released work.
5. For bulk data, upload CSV to Imports and review every row-level error. Preview never commits.
   Formula-like exported cells are neutralized for spreadsheet safety.

## Generate and compare a schedule

1. Open Schedules → New.
2. Select the released orders and planning horizon.
3. Choose FCFS, SPT, EDD, Critical Ratio or CP-SAT.
4. For CP-SAT, select delivery-first, balanced, human-first, cost-first or the supported custom
   weights. Hard constraints do not change with the objective.
5. Set a bounded time limit and run. `FEASIBLE` means an independently validated incumbent exists;
   it does not mean optimal. Read `INFEASIBLE`, `TIME_LIMIT_NO_SOLUTION`, `MODEL_INVALID` and
   `FAILED` distinctly.
6. Review the machine production timeline. Changed assignments are hatched and freeze-window
   preservation has a separate pattern; persisted recovery points/disruptions appear only when the
   run contains that evidence. Beside it, worker utilization, busy time, exact overtime and exposure
   come from the persisted horizon metrics. Tab reaches chart operation marks, and Operations is the
   exact semantic table alternative.
7. Use the worker timeline for worker-specific sequencing. Use Compare to evaluate alternatives on
   the same snapshot: its synchronized reference/compared timeline shares one time scale, and calls
   the view “recovery” only when the compared run is linked to that source. Publish only an accepted
   run. Export CSV or the print summary from an authorized run.

## Recover from a disruption

1. Open Disruptions and choose the published/source schedule.
2. Choose the observed planning day, date and local factory time. Confirm the displayed derived
   planning minute and inferred completed/in-progress/pending counts; dates outside the source
   horizon are rejected.
3. Record machine breakdown, planned maintenance, worker absence, material delay or urgent-order
   arrival. For intersected in-progress work, explicitly choose resume-remaining or restart-full;
   resume requires observed remaining processing minutes.
4. Review the affected-set preview. Completed operations remain immutable.
5. Compare local repair with full-future rescheduling. The page shows both outcomes and explains each
   machine/worker/start change; an infeasible local result is never silently widened.
6. Accept the strategy using the visible delivery/human/stability evidence and publish it through the
   normal schedule workflow.

## Simulate uncertain execution

1. From an accepted schedule/disruption workspace, choose deterministic, triangular or lognormal
   processing assumptions.
2. Enter a 32-bit base seed and at most ten interactive replications.
3. Review planned versus simulated metrics, Student-t confidence intervals, warnings and the textual
   table behind every chart.
4. Copy or reuse the seed to reproduce the scenario. Treat the result as a model-dependent estimate,
   not a production forecast.

Large research runs belong to `backend/scripts/run_experiments.py`, never an HTTP request.

## Errors and support evidence

- `401`: session missing/expired; the client refreshes a safe read once but never silently replays a
  mutation.
- `403`: role, membership or factory access denied.
- `409`: stale version, duplicate/idempotency conflict or incompatible state.
- `422`: field/constraint validation; correct the named inputs.
- `429`: active solve/simulation limit reached; wait for the admitted run to finish.
- `503`: database/Auth dependency unavailable or intentionally unconfigured.
- `504`: bounded compute timed out without a completed API response.

Copy the displayed request ID when reporting a problem. Do not send tokens, passwords, database URLs
or secret keys.

## Accessibility

All primary controls are keyboard reachable with visible focus. Status uses text as well as colour.
Charts have semantic table alternatives. If animation or a chart is uncomfortable/unavailable, use
the evidence tabs and exported/print tables. The manual keyboard/screen-reader checklist remains a
human release activity in `docs/13_SECURITY_RELEASE_CANDIDATE.md`.
