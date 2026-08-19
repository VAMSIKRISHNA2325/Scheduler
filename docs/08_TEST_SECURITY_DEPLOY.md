# 08 — Testing, Security, CI and Deployment

## 1. Quality gates

A milestone is accepted only when the checks relevant to changed code pass.

### Frontend

- formatting check;
- ESLint;
- strict TypeScript;
- Vitest/Testing Library;
- generated API-type drift check;
- Next.js production build;
- relevant Playwright journeys;
- accessibility checks for changed pages.

### Backend

- Ruff lint and format check;
- mypy;
- pytest unit/integration/API/property suites;
- solver result validation;
- deterministic fixture tests;
- coverage report;
- FastAPI/OpenAPI export.

### Database and platform

- `supabase db reset` from clean local state;
- every migration applied in order;
- database constraint/index checks;
- RLS/grant tests;
- seed/bootstrap idempotency;
- local Auth/JWT integration test;
- Vercel-compatible FastAPI/OR-Tools build/import spike;
- target-scale benchmark within documented limits;
- no secret or forbidden legacy dependency in repository/client bundle.

Never make the suite green by deleting meaningful assertions, replacing real schedules with hard-coded results or skipping failure paths.

## 2. Backend test strategy

### Unit tests

Test pure functions without database/network dependencies:

- time conversion and half-open intervals;
- calendar expansion;
- objective scaling/normalization;
- cost calculations;
- workload and risk exposure;
- schedule-change metrics;
- deterministic tie-breaking;
- canonical JSON/hash;
- CSV parsing and formula neutralization;
- error mapping;
- JWT claim-validation helpers with local keys.

### Scheduling tests

Include analytical fixtures for:

- one order/one operation;
- precedence chain;
- two operations competing for one machine;
- two operations competing for one worker;
- alternate machine;
- alternate qualified worker;
- no qualified worker;
- planned maintenance;
- worker break;
- release/material-ready/due times;
- overtime on/off;
- frozen completed operation;
- in-progress interruption modes;
- infeasible horizon;
- deterministic seed/tie;
- time-limit with and without incumbent.

Assertions:

- exact assignment where uniquely determined;
- no machine/worker overlap;
- precedence and calendars;
- correct status distinction;
- objective component arithmetic;
- reproducibility/provenance.

### Baseline tests

FCFS, SPT, EDD and Critical Ratio must satisfy the same hard constraints as the optimiser. Test deterministic tie order, earliest common slot and structured failure when no candidate exists.

### CP-SAT tests

Test:

- optional interval presence;
- exactly-one machine-worker candidate;
- resource no-overlap;
- precedence;
- blocked intervals;
- fixed/frozen assignments;
- candidate pruning equivalence on small fixtures;
- objective coefficient overflow guard;
- post-solve independent validation;
- truthful CP-SAT status mapping.

### Rescheduling tests

For every disruption:

- machine breakdown;
- worker absence;
- material delay;
- urgent order;
- planned maintenance;
- optional rework.

Test completed work remains fixed, in-progress policy is exact, affected sets are correct, local repair does not move unrelated work unless required, full repair is allowed broader change, and explanation reason codes match actual changes.

### Simulation tests

- deterministic base case matches planned schedule when no variation/event exists;
- seed derivation is reproducible;
- distributions remain valid/positive;
- resource queues do not overlap physically impossible work;
- fixed disruptions occur at configured times;
- confidence interval calculations are correct;
- bounded API replications enforced;
- offline runner resumes without duplicate experiment rows.

### API tests

Use FastAPI TestClient/HTTPX and dependency overrides where appropriate.

Test:

- missing/malformed/expired/wrong-issuer/wrong-audience JWT;
- valid JWT with missing/inactive profile;
- inactive membership;
- role restrictions;
- cross-factory IDs;
- request ID echo;
- standard error envelope;
- pagination/sort allowlist;
- body/file limits;
- idempotency same/different payload;
- active-run concurrency;
- DB transaction release around solver;
- persistence rollback after invalid solver result;
- import preview no mutation;
- import commit atomicity;
- export authorization and CSV safety.

## 3. Frontend test strategy

### Unit tests

- formatters and timezone labels;
- objective/metric display mapping;
- API error parser;
- request-ID/idempotency helpers;
- auth return-path sanitization;
- generated response runtime validators;
- Gantt data transformation;
- role/permission display rules.

### Component tests

- login, callback and access-pending;
- forms and server field errors;
- machine/worker/product/order tables;
- empty/loading/forbidden/error states;
- schedule status banner;
- machine and worker Gantt with accessible table;
- workload heat map with textual labels;
- objective contribution table;
- disruption affected-set preview;
- simulation summary/confidence interval display.

### API-client tests

Through MSW or equivalent, verify:

- bearer token attachment;
- request ID;
- idempotency key;
- refresh-once behavior;
- no unsafe automatic mutation retry;
- structured `401`, `403`, `409`, `422`, `429`, `503`, `504` handling;
- abort/timeout handling;
- no operational Supabase table calls.

### Playwright journeys

Required final journeys:

1. admin/planner sign-in;
2. viewer cannot mutate;
3. create/edit master data;
4. import preview with row errors;
5. release orders;
6. generate baseline schedule;
7. generate human-centric schedule;
8. compare metrics and charts;
9. create machine breakdown;
10. preview affected operations;
11. local/full reschedule comparison;
12. run bounded simulation;
13. export a report;
14. sign out/session expiry;
15. access pending/no membership;
16. cross-factory URL denied.

Use deterministic seeded data and avoid relying on production cloud services in ordinary PR tests.

## 4. Contract tests

- OpenAPI generation is deterministic.
- Frontend generated types match committed OpenAPI.
- Important request/response fixtures validate in Python and TypeScript.
- Error codes used by UI exist in backend registry.
- Enum values stay synchronized.
- Breaking contract changes require an explicit version/compatibility decision.

## 5. Database and Supabase tests

### Migration tests

CI/local must:

1. start the local Supabase stack;
2. run `supabase db reset`;
3. verify migration history;
4. inspect expected tables/columns/constraints/indexes;
5. run SQLAlchemy model/schema parity checks;
6. run backend repository/API integration tests;
7. rerun reset to prove reproducibility.

Never use SQLite as the substitute for PostgreSQL integration behavior.

### Constraint tests

Test:

- factory-scoped unique codes;
- skill level/risk ranges;
- positive durations/costs/quantity;
- order date ordering;
- immutable routing snapshots;
- schedule run uniqueness/idempotency;
- scheduled operation bounds;
- foreign-key delete restrictions;
- membership uniqueness;
- one active pending invite per factory/email;
- completed schedule immutability guards where implemented.

### RLS/grant tests

Using Supabase clients/tokens, prove:

- anonymous browser role cannot read operational tables;
- authenticated browser role cannot directly read/mutate operational tables;
- any allowed self-profile policy is caller-only;
- any allowed self-membership policy is caller-only;
- service/admin key is never required by frontend;
- FastAPI still rejects cross-factory access.

### Seed tests

- disabled unless `DEMO_SEED_ALLOWED=true`;
- idempotent on repeated execution;
- no duplicate Auth users/profiles/memberships;
- no password/secret output;
- no production deletion;
- expected 6 machines, 10 workers, 5 products, 30 orders;
- every released operation has a feasible machine-worker candidate;
- stable codes and deterministic dates relative to configured planning anchor.

## 6. Performance tests

### Solver fixtures

Maintain:

- tiny analytical fixture;
- small UI fixture;
- target fixture around 30 orders/6 machines/10 workers and bounded operations;
- upper interactive limit fixture around configured maximum;
- disruption fixture;
- simulation smoke fixture.

Record:

- validation/build time;
- candidate count;
- solve wall time;
- status/objective/bound/gap;
- process memory when practical;
- serialized response size;
- Vercel cold/warm runtime evidence.

Do not use a performance threshold that falsely requires `OPTIMAL`; target may validly return `FEASIBLE` within the limit.

### Frontend

Verify:

- Gantt with target operations remains responsive;
- chart library is dynamically loaded;
- large operation data is paginated/virtualized where needed;
- no accidental server-only dependency enters the client bundle;
- key pages meet reasonable accessibility and layout expectations at mobile/tablet/desktop widths.

## 7. Security threat model

### Assets

- Supabase sessions/JWTs;
- backend secret key;
- database credentials;
- factory data;
- worker identity/workload data;
- schedules and economic estimates;
- audit trail;
- research result integrity.

### Unauthorized factory access

Controls:

- verified JWT;
- database-backed active membership;
- factory-scoped repositories;
- role dependencies;
- object ownership checks;
- cross-factory tests;
- limited browser grants/RLS.

### Token theft/forgery

Controls:

- HTTPS;
- cookie-aware Supabase SSR;
- no token logging;
- signature/issuer/audience/expiry verification;
- bounded JWKS cache and key refresh;
- no authorization from metadata alone;
- short session settings consistent with demonstration needs.

### Secret leakage

Controls:

- frontend publishable key only;
- backend secret/DB URL in backend Vercel project only;
- `.env*` ignored;
- secret scanning;
- bundle inspection;
- log redaction;
- no complete config echo endpoint.

### CSV/spreadsheet injection

Controls:

- strict file/row/cell limits;
- encoding/header validation;
- normalized parsing;
- neutralize exported cells beginning with `=`, `+`, `-`, `@` after leading whitespace rules;
- safe content disposition and filenames;
- no shell/SQL construction from values.

### Denial of service through solving

Controls:

- request/operation/candidate/horizon limits;
- CP-SAT time/search-worker limit;
- per-user/factory active-run limit;
- simulation replication limit;
- body/response caps;
- no public anonymous solve endpoint;
- offline large experiments.

### Tampered/invalid solver output

Controls:

- pure in-process module;
- independent result validation;
- recomputed metrics;
- atomic persistence;
- provenance/hash;
- failure injection tests.

### Broken audit trail

Controls:

- append-only audit API behavior;
- bounded redacted summary;
- request IDs;
- actor/factory/run identifiers;
- no delete through ordinary UI;
- migration/backup/release records.

### Sensitive worker monitoring

Controls:

- minimum personal data;
- anonymized demo data;
- workload/exposure scheduling support, not medical diagnosis;
- no facial/biometric tracking;
- role-limited visibility;
- export redaction where needed;
- explicit documentation of assumptions.

## 8. Security implementation checklist

- [x] strict frontend CSP/security headers compatible with required scripts;
- [x] exact CORS origins, no production wildcard;
- [x] secure auth callback/return URL allowlist;
- [x] JWT signature/issuer/audience/expiry tests;
- [x] active profile and membership required;
- [x] role checks on server;
- [x] factory scope on every repository query;
- [x] RLS/grants versioned and tested;
- [x] backend secret/DB URL absent from frontend;
- [x] request/file/solver/simulation limits;
- [x] idempotency and active-run controls;
- [x] CSV import/export safety;
- [x] generic production errors;
- [x] structured redacted logs;
- [x] dependency/secret scanning;
- [x] no application password table;
- [x] no migration-on-start;
- [x] no DB transaction during compute;
- [x] no direct operational Supabase frontend access.

## 9. CI workflow

### Pull request jobs

1. repository policy/path/forbidden-technology check;
2. frontend install, lint, typecheck, unit tests and build;
3. backend install, Ruff, mypy, unit tests;
4. local Supabase start/reset and DB/RLS integration tests;
5. OpenAPI generation and frontend type drift;
6. solver benchmark smoke;
7. Playwright against local services where practical;
8. secret/dependency scanning;
9. archive safe coverage/test reports.

### Main/release jobs

- all PR gates;
- full E2E;
- remote migration dry-run/approval;
- preview deployment smoke;
- selected target benchmark;
- research smoke config;
- release provenance record.

### CI rules

- pin action/dependency versions appropriately;
- no production credentials in forked/untrusted workflows;
- no migration push from pull requests;
- fail on generated-contract drift;
- fail on obsolete `apps/` layout or forbidden dependencies;
- fail on accidental large research artifacts;
- mark cloud jobs specifically blocked/skipped only when credentials are genuinely unavailable.

## 10. Local development validation sequence

```bash
# Backend/Supabase
cd backend
supabase start
supabase db reset
python -m venv .venv
# activate environment
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy app tests
pytest
python scripts/export_openapi.py
python scripts/verify_schema.py
python scripts/benchmark_solver.py --fixture target --time-limit 20

# Frontend
cd ../frontend
corepack enable
pnpm install --frozen-lockfile
pnpm lint
pnpm typecheck
pnpm test
pnpm contracts:check
pnpm build
pnpm playwright test

# Root
cd ..
python scripts/verify_repository_boundaries.py
python scripts/check_all.py
```

Document exact Windows PowerShell equivalents where commands differ.

## 11. Early Vercel/Supabase feasibility spike

Complete before investing in full UI.

### Backend spike

1. deploy minimal FastAPI from root `backend`;
2. call `/health` and `/version`;
3. import OR-Tools in the deployed function;
4. solve the tiny analytical fixture;
5. connect to development Supabase via transaction pooler and execute `select 1`;
6. verify a real development Supabase JWT;
7. call protected `/api/v1/auth/me`;
8. record package size, cold/warm time, memory/duration settings and logs;
9. retain automated test, remove public debug endpoint.

### Frontend spike

1. deploy minimal Next.js from root `frontend`;
2. sign in through Supabase SSR flow;
3. call protected backend `/me`;
4. verify CORS and session refresh;
5. inspect client bundle/env exposure;
6. record preview/production redirect configuration.

If OR-Tools does not fit measured Vercel constraints, do not silently change architecture. Record evidence in ExecPlan and obtain user approval for a revised compute deployment. Continue all local implementation that is independent of the blocker.

## 12. Supabase environments

Preferred:

- local Supabase stack;
- separate hosted development project;
- separate hosted production project.

For each hosted project configure:

- region;
- Auth site URL;
- exact local/preview/production redirect URLs;
- public sign-up policy;
- email templates/SMTP as required;
- current publishable key;
- backend secret key only where needed;
- JWT signing/JWKS verification;
- transaction-pooler runtime URL;
- backups appropriate to the plan;
- linked CLI project/ref in the controlled environment.

Never use production for automated tests or routine local development.

## 13. Vercel projects

### Frontend

- Git repository: same monorepo;
- root: `frontend`;
- framework: Next.js;
- environment variables:

```text
NEXT_PUBLIC_APP_NAME
NEXT_PUBLIC_APP_ENV
NEXT_PUBLIC_API_BASE_URL
NEXT_PUBLIC_SUPABASE_URL
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
NEXT_PUBLIC_DEFAULT_TIMEZONE
```

No database URL, secret key or admin credential.

### Backend

- Git repository: same monorepo;
- root: `backend`;
- framework/runtime: FastAPI/Python;
- ASGI entry: `api/index.py`;
- environment variables:

```text
APP_ENV
APP_VERSION
API_PREFIX
DATABASE_URL
SUPABASE_URL
SUPABASE_PUBLISHABLE_KEY
SUPABASE_SECRET_KEY             # only when invites/bootstrap required
SUPABASE_JWKS_URL
SUPABASE_JWT_ISSUER
SUPABASE_EXPECTED_AUDIENCE
FRONTEND_ORIGINS
FRONTEND_ORIGIN_REGEX
DB_CONNECT_TIMEOUT_SECONDS
DB_STATEMENT_TIMEOUT_MS
API_MAX_REQUEST_BYTES
API_DEFAULT_PAGE_SIZE
API_MAX_PAGE_SIZE
SOLVER_MAX_OPERATIONS
SOLVER_MAX_ORDERS
SOLVER_MAX_CANDIDATES
SOLVER_MAX_HORIZON_MINUTES
SOLVER_DEFAULT_TIME_LIMIT_SECONDS
SOLVER_HARD_TIME_LIMIT_SECONDS
SOLVER_DEFAULT_SEARCH_WORKERS
SOLVER_MAX_SIM_REPLICATIONS
SOLVER_MAX_RESPONSE_BYTES
MAX_ACTIVE_SOLVES_PER_USER
MAX_ACTIVE_SOLVES_PER_FACTORY
APP_DEFAULT_TIMEZONE
APP_CURRENCY
```

Demo passwords are not permanent production runtime variables after bootstrap.

## 14. Database release process

1. review migration SQL and destructive/locking risk;
2. run `supabase db reset` locally;
3. run DB/RLS/integration tests;
4. link the correct non-production project;
5. run `supabase migration list`;
6. run `supabase db push --dry-run`;
7. apply to development/staging;
8. run verification and smoke tests;
9. confirm backup/rollback plan;
10. approve production change;
11. link/target production carefully;
12. run dry-run again;
13. run `supabase db push`;
14. record migration versions and project ref;
15. deploy backend, then frontend;
16. run production smoke.

Never run remote reset. Never apply schema changes automatically during backend cold start.

## 15. Deployment sequence

1. merge tested code;
2. verify CI and migration review;
3. apply Supabase migrations through controlled CLI release;
4. run `backend/scripts/verify_schema.py` against target;
5. securely bootstrap/invite first admin if needed;
6. deploy backend project;
7. verify health/version/readiness;
8. verify real Auth `/me` and one protected read;
9. run small schedule and persistence smoke;
10. deploy frontend with final backend/Supabase public values;
11. test login, factory navigation and protected workflow;
12. run RLS direct-access denial test;
13. inspect logs/bundles for secrets;
14. record Git SHA, Vercel deployment IDs, Supabase project ref and migration version;
15. remove temporary demo/spike access.

## 16. Production smoke test

- frontend loads;
- login/logout/session refresh works;
- `/health`, `/ready`, `/version` work safely;
- `/auth/me` returns correct membership;
- viewer denied a mutation;
- planner can read demo master data;
- small schedule persists and reloads;
- Gantt/metrics render;
- one breakdown preview/reschedule succeeds;
- one bounded simulation succeeds;
- export downloads safely;
- anonymous/authenticated direct operational table access is denied;
- cross-factory access denied;
- logs contain request IDs, not secrets.

## 17. Rollback

### Application

- retain previous Vercel deployment;
- promote/rollback application deployment when schema remains compatible;
- do not roll back code across an incompatible destructive schema.

### Database

- prefer forward corrective migrations;
- use additive/backward-compatible migrations where practical;
- for destructive changes, document backup/restore or reversal before application;
- never edit applied migration files to simulate rollback;
- record incident/migration state.

## 18. Observability

Backend logs/metrics should support:

- request count, status and latency;
- Auth/JWKS failures by code;
- DB connection/query timing category;
- active solve rejections;
- validation failures;
- solver status/duration/operation/candidate count;
- simulation duration/replications;
- import/export counts;
- deployment/version identifiers.

Do not collect worker-sensitive telemetry beyond the product need.

## 19. Final release checklist

- [x] only `frontend/` and `backend/` are deployable application roots;
- [x] no Streamlit, Neon, Drizzle, Auth.js, Alembic or separate solver remains;
- [x] Supabase development and production separated;
- [x] frontend contains publishable key only;
- [x] backend JWT/member/role authorization tested;
- [x] RLS/grants block direct operational browser access;
- [x] transaction-pooler configuration verified;
- [x] SQL migration chain reset/push evidence recorded;
- [x] no migration-on-start;
- [x] all quality gates pass;
- [x] target benchmark evidence recorded;
- [x] both Vercel root projects pass smoke;
- [x] seed/bootstrap disabled or restricted appropriately;
- [x] final claims trace to generated results;
- [x] user/developer/deployment/research documentation complete.

All items are now backed by real hosted evidence from the 2026-08-10 cloud-completion session:
`docs/14_DEPLOYMENT_RECORD.md` and `.agent/EXECPLAN.md` record the exact commands, hosted project
references, migration versions, Vercel deployment IDs and authenticated production smoke results. Two
residual, explicitly recorded items remain: literal Git clean-clone evidence (workspace still has no
`.git` metadata) and a cold-start-vs-SSR-timeout race observed once on the dashboard's first request
to a cold backend function (reproduced-cleared on retry; see EXECPLAN Phase 12).
