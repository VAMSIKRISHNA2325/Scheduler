# 10 — Codex Phase Prompts

Use the master prompt for continuous implementation. Use an individual prompt below when supervising one milestone at a time. Codex must always read `AGENTS.md`, the nested instructions, `.agent/PLANS.md`, `.agent/EXECPLAN.md` and the relevant specifications before editing.

Every milestone ends with:

- updated ExecPlan progress, decisions and evidence;
- formatting/lint/type/test/build commands;
- fixes for failures rather than skips;
- focused commit when permitted;
- no unsupported performance claim.

## Prompt 0 — Audit and reconcile

Implement milestone M0 only.

Audit the current repository before changing implementation code. Record the repository tree, frameworks, lockfiles, tests, deployment files, database code, authentication, OR-Tools use, Streamlit/Neon/Drizzle/Auth.js references, `apps/web`, `apps/solver`, secrets and uncommitted changes. Update Current repository state, progress, decisions, discoveries and blockers in `.agent/EXECPLAN.md`.

Map every existing code area to the required final structure:

- `frontend/` for all Next.js/UI/Auth-client work;
- `backend/` for all FastAPI/database/migrations/scheduling/simulation work.

Mark files retain, move, refactor, replace or remove. Do not delete useful code before replacement tests exist. Run existing safe checks and report exact results. Stop after M0 is fully recorded.

## Prompt 1 — Scaffold and deployment feasibility

Implement milestone M1 only.

Create the required top-level `frontend/` and `backend/` layout. Do not create an `apps/` or shared deployable package hierarchy. Scaffold:

- Next.js App Router strict-TypeScript frontend with Supabase SSR auth client factories;
- FastAPI Python backend with config, request IDs, error envelope, SQLAlchemy/psycopg, OR-Tools and tests;
- `backend/supabase/` using the Supabase CLI;
- root documentation, CI skeleton and cross-project verification scripts.

Prove four deployment-critical items early:

1. OR-Tools imports and solves the analytical three-job fixture in the Vercel-compatible backend runtime.
2. FastAPI health/version work.
3. Backend connects to local/non-production Supabase PostgreSQL and runs a bounded `select 1`.
4. Backend verifies a real local Supabase access token and `/api/v1/auth/me` returns a seeded test profile/membership.

Build a minimal protected frontend page that signs in through Supabase and calls backend `/me`. Confirm no database URL or secret key enters the client bundle. Attempt local Vercel builds and preview deployment when credentials exist. Update the ExecPlan with cold/warm/package observations. Do not build the full UI yet.

## Prompt 2 — Contracts and validation

Implement milestone M2 only.

Inside `backend/`, define the complete Pydantic/domain scheduling request and result models from `docs/04_SOLVER_MODEL.md`, including metadata, machines, workers, orders, operations, calendars, objective, prior schedule and disruptions. Implement strict schema/domain validation, identifier uniqueness, time rules, routing/candidate feasibility and structured diagnostics.

Create analytical fixtures with expected feasibility. Implement deterministic canonical JSON utilities and schema versions. Export deterministic OpenAPI to `backend/openapi/openapi.json`; generate frontend TypeScript types into `frontend/src/lib/api/generated/`; add drift checks. Do not add database-dependent scheduling logic to pure solver modules.

## Prompt 3 — Baseline schedulers

Implement milestone M3 only.

Build feasible FCFS, SPT, EDD and Critical-Ratio dispatching schedulers in `backend/app/scheduling/baselines`. They must use the same hard constraints as the optimized model: operation precedence, release/material readiness, machine-worker candidate compatibility, calendars, one-operation capacity, horizon and frozen states where applicable.

Implement earliest common slot, deterministic tie-breaking, structured failure diagnostics and all required metrics. Add analytical and property tests. Do not call the database from baseline functions.

## Prompt 4 — CP-SAT core

Implement milestone M4 only.

Create small prototypes/tests for optional machine-worker intervals, exact-one assignment, precedence, machine/worker no-overlap and calendar blocking. Then implement the production CP-SAT flexible-job-shop model in pure backend scheduling modules.

Add candidate pruning, hard constraints, completion/tardiness/makespan variables, fixed candidate setup, bounded parameters, status mapping and independent post-solve feasibility validation. Retain reproducibility metadata. Do not silently soften hard constraints or report OPTIMAL unless CP-SAT does.

## Prompt 5 — Human-centric objective and metrics

Implement milestone M5 only.

Add worker assigned-load, regular-capacity excess, overtime reporting, workload imbalance, ergonomic exposure, setup, tardiness, makespan, schedule stability and operating-cost calculations. Implement objective normalization/scaling, overflow checks and documented modes: delivery, worker, cost, balanced, recovery and custom.

Return transparent raw values, scales, weights, coefficients and contribution values. Add tests showing intended trade-off direction without requiring the proposed method to beat every baseline. Avoid medical/fatigue claims.

## Prompt 6 — Disruption recovery

Implement milestone M6 only.

Implement machine breakdown, worker absence, material delay, urgent order, planned maintenance and optional rework. Implement current-time execution-state validation, affected-set classification, interruption policies, local repair, freeze-window repair and full future reschedule.

Freeze completed work; handle in-progress work exactly as specified. Add schedule-change metrics, local-vs-full comparison and deterministic reason-code explanations. Add analytical tests for each disruption and confirm no unaffected completed operation changes.

## Prompt 7 — Simulation and experiments

Implement milestone M7 only.

Implement the bounded SimPy execution model, deterministic/triangular/lognormal processing distributions, fixed disruptions, optional stochastic breakdowns, rework and reproducible seed derivation. Return per-replication metrics and aggregate mean, standard deviation and confidence intervals.

Create offline experiment runner under `backend/scripts` or `backend/research`; support YAML/JSON configs, resumable tidy output, provenance and smoke runs. Interactive APIs remain bounded and Vercel-safe. Large result files stay outside production database/Git.

## Prompt 8 — Supabase schema, Auth, RLS and seed

Implement milestone M8 only.

Use Supabase PostgreSQL and Supabase Auth. Create canonical timestamped SQL migrations under `backend/supabase/migrations`; do not add Alembic. Implement all enums, tables, constraints, indexes, Auth-linked `profiles`, `factory_members`, invitations, calendars, master data, orders, immutable schedules, metrics, disruptions, simulations and audit tables.

Add the reviewed Auth-user-to-profile trigger. Enable RLS on all application tables. Direct browser roles must not access operational tables; any self-profile/membership policies must be narrow and tested. Configure SQLAlchemy/psycopg in backend with local direct connection and production Supavisor transaction pooling.

Implement:

- Supabase JWT verification and AuthContext;
- factory role dependencies;
- backend-only Admin invite/bootstrap client;
- idempotent `bootstrap_admin.py` and `seed_demo.py`;
- deterministic 6-machine/10-worker/5-product/30-order demo data;
- database, Auth and RLS integration tests;
- `supabase db reset` and schema verification.

No password hash or secret key may appear in application tables/frontend.

## Prompt 9 — Backend API and immutable persistence

Implement milestone M9 only.

Build the complete FastAPI service layer and public `/api/v1` routes from `docs/05_API_CONTRACTS.md`. Implement factory-scoped repositories/services, calendar expansion, immutable routing snapshots, canonical problem building, SHA-256 hashes, idempotency, active-solve limits and request IDs.

For schedule creation:

- read and commit the `SOLVING` snapshot;
- release the DB transaction;
- execute the pure scheduling module;
- independently validate the result;
- persist operations/metrics/final status atomically.

Implement publication, comparisons, disruption preview/rescheduling, simulation persistence, CSV import/commit, exports and audit. Add real PostgreSQL integration tests and API authorization tests. Do not hold database connections during OR-Tools/SimPy.

## Prompt 10 — Frontend master data, orders and imports

Implement milestone M10 only.

Build the Next.js application shell, Supabase login/session refresh, protected routes, `/me` bootstrap, active factory context and role-aware navigation. Implement typed backend client with access token, request ID, error envelope, refresh-once and idempotency behaviour.

Build complete interfaces for machines, skills, workers, calendars, products/routings, orders and import preview/commit. All operational reads/writes go to FastAPI; do not use `supabase.from` for application tables. Include validation, loading, empty, forbidden and error states plus accessible responsive behaviour.

## Prompt 11 — Scheduling and analysis frontend

Implement milestone M11 only.

Build schedule list, new-schedule wizard, validation preview, bounded solving state, schedule detail, machine/worker Gantt, accessible tables, orders, workload, objective, provenance, comparison, reports and exports. Use generated API types and critical runtime schemas.

Clearly distinguish OPTIMAL, FEASIBLE, INFEASIBLE, TIME_LIMIT_NO_SOLUTION and FAILED. Display objective trade-offs and request IDs. Do not claim industrial improvement beyond actual generated scenario results.

## Prompt 12 — Disruption and simulation frontend

Implement milestone M12 only.

Build the disruption console: current state, type-specific forms, affected-operation preview, interruption choices, repair strategy, local/full comparison, change explanations and result navigation. Build interactive simulation configuration/results and link to offline research documentation.

Enforce backend limits in UI but rely on backend validation as authority. Add component and E2E tests for breakdown, absence, delay, urgent order and simulation.

## Prompt 13 — Hardening

Implement milestone M13 only.

Execute security, contract, database and end-to-end hardening. Test JWT signature/issuer/audience/expiry, role updates, cross-factory denial, RLS direct-access denial, CORS, redirect allowlists, CSV injection, body limits, idempotency, concurrency, result validation, migration replay, seed idempotency and secret leakage.

Run full frontend/backend/database/contract/E2E suites. Add automated guard that fails if deployable `apps/` folders, Neon, Drizzle, Auth.js, Streamlit, Alembic or frontend database/secret imports remain. Fix root causes instead of weakening tests.

## Prompt 14 — Vercel and Supabase deployment

Implement milestone M14 only. Follow `docs/08_TEST_SECURITY_DEPLOY.md`.

Prepare two Vercel projects from the same repository:

- frontend root `frontend`;
- backend root `backend`.

Prepare development/production Supabase environments. Configure Auth URLs, publishable keys, backend secret key where needed, JWKS settings and Supavisor transaction-mode `DATABASE_URL`. Review and push SQL migrations with Supabase CLI. Bootstrap admin securely.

Deploy backend first, test health/readiness, real Auth `/me`, DB connection and small schedule. Deploy frontend with final API/Supabase values, then run full smoke and RLS denial tests. Inspect bundles/logs for secrets. Document rollback and exact project settings.

When credentials are unavailable, complete Vercel configs, local builds, environment checklist and click-by-click instructions; mark only cloud verification blocked.

## Prompt 15 — Research outputs and final acceptance

Implement milestone M15 only.

Run smoke, normal and selected factorial experiments from committed configs. Generate tidy reproducible results, solver/provenance manifests, confidence intervals, paired comparisons, deterministic-vs-stochastic analysis and local-vs-full recovery analysis. Create charts/tables through scripts.

Finish architecture, data dictionary, formulation, assumptions, validation, Supabase/Vercel deployment, user guide and demonstration script. Trace every result claim to generated files. Run a clean-clone local setup and final deployed acceptance where credentials exist. Update the final retrospective and definition-of-done evidence.

## Recovery prompt — Continue after interruption

Read all AGENTS files and `.agent/EXECPLAN.md`. Inspect Git status and current code/tests. Do not assume the previous agent's prose is accurate until verified. Identify the first incomplete acceptance criterion in the active milestone, reproduce current failures, update the plan and continue. Preserve the final `frontend/` and `backend/` architecture and Supabase decisions.

## Review prompt — Independent final audit

Act as an independent senior reviewer. Read all instructions/specifications. Audit the repository against every global definition-of-done item and non-negotiable requirement. Run the complete test/build/migration/contract/E2E suite. Inspect:

- top-level layout;
- frontend Supabase Auth implementation;
- absence of direct application-table access from frontend;
- backend JWT and tenant authorization;
- Supabase migrations/RLS;
- SQLAlchemy pooler configuration;
- solver correctness and independent validation;
- immutable persistence;
- Vercel roots/environments;
- secret exposure;
- research reproducibility.

Report blocking, important and minor findings with file paths and evidence. Do not mark complete when a required cloud check lacks credentials; mark that check specifically blocked while judging all local evidence.
