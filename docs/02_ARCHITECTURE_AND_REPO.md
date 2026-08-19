# 02 — Architecture, Repository and Runtime Plan

## 1. Architectural decisions

### ADR-001 — Two explicit application roots

Use one Git repository with exactly two deployable code folders:

- `frontend/` for Next.js and browser-facing concerns;
- `backend/` for FastAPI, persistence, scheduling, simulation and research code.

Root-level folders contain only documentation, CI, agent plans and cross-project scripts.

Reasons:

- all frontend files and backend files are physically separated;
- the structure is easy to explain during academic evaluation;
- Vercel can connect two projects to the same repository using separate root directories;
- Python and Node dependencies never share a deployment bundle;
- security and ownership reviews are simpler;
- the repository avoids an unnecessarily abstract `apps/`/`packages/` hierarchy.

Do not create `apps/web`, `apps/solver`, `packages/contracts` or a third deployable service unless the user explicitly approves an architecture change and the ExecPlan records it.

### ADR-002 — FastAPI is the only operational backend

FastAPI owns:

- authentication-token verification;
- factory and role authorization;
- SQLAlchemy persistence;
- master-data, order, import, export and audit APIs;
- canonical problem-snapshot construction;
- baseline and CP-SAT scheduling;
- disruption recovery;
- simulation;
- immutable result persistence;
- OpenAPI generation.

OR-Tools and SimPy are internal backend modules, not a separately deployed solver API.

The pure scheduling layer still receives complete input snapshots and does not query the database. This preserves reproducibility and testability without adding a network boundary.

### ADR-003 — Supabase supplies Auth and PostgreSQL

Use Supabase for:

- email/password authentication;
- session refresh and JWT issuance;
- managed PostgreSQL;
- local Auth/Postgres development through the Supabase CLI;
- SQL migration deployment;
- Supavisor connection pooling;
- optional Auth Admin invite/bootstrap operations.

Do not use Neon, Auth.js, custom password hashes or Drizzle.

### ADR-004 — Frontend uses Supabase only for identity/session

The frontend may use Supabase clients for:

- sign in;
- sign out;
- session refresh;
- auth callback handling;
- current-user/claim verification for page protection;
- password-reset flow when enabled.

The frontend must not read or mutate operational tables using `supabase.from`, RPC, the Data API or SQL. Every business operation goes through FastAPI.

### ADR-005 — Supabase JWT at the API boundary

For each protected request, the frontend sends:

```text
Authorization: Bearer <supabase-access-token>
```

FastAPI verifies:

- supported algorithm and key ID;
- signature using cached JWKS or an approved verification method;
- expiry and not-before values;
- issuer;
- expected audience/role as configured;
- UUID `sub`.

The backend then loads `profiles` and `factory_members`. Roles and factory access never come from untrusted client data or user metadata alone.

### ADR-006 — SQLAlchemy at runtime; Supabase SQL migrations for schema

Use SQLAlchemy 2 for runtime queries, repositories and transactions.

Use timestamped SQL files under:

```text
backend/supabase/migrations/
```

as the only schema history. Local and remote migration state is managed by the Supabase CLI. Do not maintain Alembic or another parallel migration history.

### ADR-007 — Bounded synchronous interactive compute

Interactive schedule creation, rescheduling and small simulations execute synchronously with strict limits. Do not implement an in-memory background queue on Vercel.

Long factorial experiments run from offline scripts under `backend/scripts/` or `backend/research/` and write tidy result files outside the production database.

Limits must cover:

- request bytes;
- orders and operations;
- machine-worker candidate count;
- horizon minutes;
- solver seconds;
- search workers;
- simulation replications;
- response bytes;
- simultaneous runs per user and factory.

### ADR-008 — Immutable schedule snapshots

Every schedule run stores:

- canonical input snapshot;
- input hash;
- schema/algorithm/objective versions;
- parameters and seed;
- complete scheduled-operation result;
- metrics, diagnostics and solver provenance;
- source run for rescheduling;
- actor and timestamps.

A completed run is never edited in place. A reschedule creates another run linked to its source.

### ADR-009 — Integer-minute solver time

- PostgreSQL stores UTC `timestamptz`.
- Factory settings store an IANA timezone.
- Backend expands local calendars and converts them to integer minute offsets from `planning_start_utc`.
- Solver intervals are half-open `[start, end)`.
- Frontend renders times in the factory timezone and shows the timezone explicitly.

### ADR-010 — FastAPI OpenAPI is the HTTP contract source

- Pydantic models and FastAPI routes define the API.
- `backend/scripts/export_openapi.py` writes deterministic `backend/openapi/openapi.json`.
- Frontend generates types into `frontend/src/lib/api/generated/`.
- Generated files are committed.
- CI fails when regeneration creates a diff.
- Critical schedule payloads also receive runtime validation in the frontend.

## 2. Target repository structure

```text
repo-root/
├── AGENTS.md
├── README.md
├── CONTRIBUTING.md
├── .editorconfig
├── .gitignore
├── .nvmrc
├── scripts/
│   ├── check_all.py
│   ├── dev_help.py
│   └── verify_repository_boundaries.py
├── .github/
│   └── workflows/
│       ├── ci.yml
│       ├── contract-check.yml
│       └── deployment-smoke.yml
├── .agent/
│   ├── PLANS.md
│   └── EXECPLAN.md
├── frontend/
│   ├── AGENTS.md
│   ├── README.md
│   ├── package.json
│   ├── pnpm-lock.yaml
│   ├── tsconfig.json
│   ├── next.config.ts
│   ├── eslint.config.mjs
│   ├── vitest.config.ts
│   ├── playwright.config.ts
│   ├── vercel.json                  # only when defaults are insufficient
│   ├── .env.example
│   ├── public/
│   │   ├── templates/
│   │   └── icons/
│   ├── src/
│   │   ├── app/
│   │   │   ├── (auth)/
│   │   │   │   ├── login/page.tsx
│   │   │   │   ├── forgot-password/page.tsx
│   │   │   │   └── reset-password/page.tsx
│   │   │   ├── auth/callback/route.ts
│   │   │   ├── (app)/
│   │   │   │   ├── layout.tsx
│   │   │   │   ├── dashboard/page.tsx
│   │   │   │   ├── machines/
│   │   │   │   ├── skills/
│   │   │   │   ├── workers/
│   │   │   │   ├── calendars/
│   │   │   │   ├── products/
│   │   │   │   ├── orders/
│   │   │   │   ├── imports/
│   │   │   │   ├── schedules/
│   │   │   │   ├── disruptions/
│   │   │   │   ├── experiments/
│   │   │   │   ├── reports/
│   │   │   │   ├── audit/
│   │   │   │   └── settings/
│   │   │   ├── error.tsx
│   │   │   ├── loading.tsx
│   │   │   └── not-found.tsx
│   │   ├── components/
│   │   │   ├── ui/
│   │   │   ├── forms/
│   │   │   ├── tables/
│   │   │   ├── charts/
│   │   │   ├── schedules/
│   │   │   └── feedback/
│   │   ├── lib/
│   │   │   ├── supabase/
│   │   │   │   ├── browser.ts
│   │   │   │   ├── server.ts
│   │   │   │   └── middleware.ts
│   │   │   ├── api/
│   │   │   │   ├── client.ts
│   │   │   │   ├── errors.ts
│   │   │   │   ├── idempotency.ts
│   │   │   │   └── generated/
│   │   │   ├── auth/
│   │   │   ├── formatting/
│   │   │   └── validation/
│   │   ├── hooks/
│   │   ├── types/
│   │   └── test/
│   └── e2e/
├── backend/
│   ├── AGENTS.md
│   ├── README.md
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── requirements-research.txt
│   ├── vercel.json
│   ├── .env.example
│   ├── api/
│   │   └── index.py                  # Vercel ASGI entrypoint
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── errors.py
│   │   │   ├── logging.py
│   │   │   ├── request_id.py
│   │   │   └── limits.py
│   │   ├── auth/
│   │   │   ├── claims.py
│   │   │   ├── jwt_verifier.py
│   │   │   ├── dependencies.py
│   │   │   ├── permissions.py
│   │   │   └── supabase_admin.py
│   │   ├── api/v1/
│   │   │   ├── router.py
│   │   │   ├── health.py
│   │   │   ├── me.py
│   │   │   ├── factories.py
│   │   │   ├── machines.py
│   │   │   ├── workers.py
│   │   │   ├── skills.py
│   │   │   ├── calendars.py
│   │   │   ├── products.py
│   │   │   ├── orders.py
│   │   │   ├── imports.py
│   │   │   ├── schedules.py
│   │   │   ├── disruptions.py
│   │   │   ├── simulations.py
│   │   │   ├── exports.py
│   │   │   └── audit.py
│   │   ├── db/
│   │   │   ├── engine.py
│   │   │   ├── session.py
│   │   │   ├── models/
│   │   │   ├── repositories/
│   │   │   └── unit_of_work.py
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── domain/
│   │   ├── scheduling/
│   │   │   ├── validation/
│   │   │   ├── baselines/
│   │   │   ├── optimization/
│   │   │   ├── rescheduling/
│   │   │   ├── explanations/
│   │   │   ├── metrics/
│   │   │   └── result_validation/
│   │   ├── simulation/
│   │   └── exports/
│   ├── supabase/
│   │   ├── config.toml
│   │   ├── migrations/
│   │   │   └── <timestamp>_initial_schema.sql
│   │   ├── seed.sql
│   │   └── tests/
│   │       └── rls.sql
│   ├── openapi/
│   │   └── openapi.json
│   ├── scripts/
│   │   ├── bootstrap_admin.py
│   │   ├── seed_demo.py
│   │   ├── export_openapi.py
│   │   ├── verify_schema.py
│   │   ├── benchmark_solver.py
│   │   └── run_experiments.py
│   ├── research/
│   │   ├── experiment-configs/
│   │   ├── notebooks/
│   │   ├── results/.gitkeep
│   │   └── README.md
│   └── tests/
│       ├── fixtures/
│       ├── unit/
│       ├── integration/
│       ├── api/
│       ├── database/
│       └── property/
└── docs/
    ├── architecture/
    ├── research/
    ├── user-guide/
    └── data-dictionary/
```

Framework-generated filenames may change with current supported conventions, but the `frontend/` and `backend/` boundary may not.

## 3. Component responsibilities

### Frontend

Owns:

- auth screens and Supabase session cookies;
- route protection and session refresh;
- active-factory UI context;
- forms, client validation and UI state;
- typed FastAPI calls;
- loading/empty/error/forbidden states;
- tables, charts and accessible alternatives;
- download handling;
- Playwright journeys.

Does not own:

- database queries/schema;
- role authorization;
- schedule feasibility or KPI truth;
- routing snapshots;
- import commit;
- schedule persistence;
- audit creation.

### Backend

Owns:

- token verification;
- current profile and membership lookup;
- factory scope and role checks;
- SQLAlchemy transactions;
- canonical validation;
- routing/order snapshots;
- all scheduling and rescheduling;
- simulation;
- metrics and cost calculation;
- independent output validation;
- immutable persistence;
- import/export/audit;
- OpenAPI.

### Supabase

Owns:

- credential storage;
- email/password sign-in;
- access/refresh token issuance;
- `auth.users`;
- PostgreSQL;
- local development services;
- connection pooling;
- optional invitation/recovery email delivery.

## 4. Technology selection

### Frontend

- current stable Next.js App Router supported by Vercel;
- React and strict TypeScript;
- Node LTS pinned in `.nvmrc` and package engines;
- pnpm with committed lockfile;
- Tailwind CSS and accessible UI primitives;
- React Hook Form and Zod;
- TanStack Table;
- TanStack Query when cached client data is useful;
- Plotly dynamically loaded for Gantt/heat maps;
- `@supabase/supabase-js` and `@supabase/ssr`;
- OpenAPI TypeScript generator;
- Vitest, Testing Library, MSW and Playwright.

### Backend

- Python 3.12-compatible project;
- FastAPI and Uvicorn;
- Pydantic v2 and pydantic-settings;
- SQLAlchemy 2 and psycopg 3;
- PyJWT/cryptography or another approved verified-JWT implementation;
- HTTPX for controlled Supabase Admin/Auth calls;
- OR-Tools CP-SAT;
- SimPy;
- pytest, pytest-cov, Ruff and mypy;
- Hypothesis when useful for model properties;
- Pandas/SciPy/Statsmodels/PyArrow/Matplotlib in research requirements unless an endpoint truly needs them.

Codex selects mutually compatible current stable versions, documents the choice and commits lockfiles. Do not copy stale versions from this document.

## 5. Environment variables

### `frontend/.env.local`

```text
NEXT_PUBLIC_APP_NAME=Human-Centric Scheduler
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:54321
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=
NEXT_PUBLIC_DEFAULT_TIMEZONE=Asia/Kolkata
NEXT_PUBLIC_APP_ENV=development
```

Only harmless display settings and Supabase public values may use `NEXT_PUBLIC_`. Never put a database URL, secret key, password or JWT signing secret in frontend variables.

### `backend/.env`

```text
APP_ENV=development
APP_VERSION=0.1.0
API_PREFIX=/api/v1
DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:54322/postgres
SUPABASE_URL=http://127.0.0.1:54321
SUPABASE_PUBLISHABLE_KEY=
SUPABASE_SECRET_KEY=
SUPABASE_JWKS_URL=http://127.0.0.1:54321/auth/v1/.well-known/jwks.json
SUPABASE_JWT_ISSUER=http://127.0.0.1:54321/auth/v1
SUPABASE_EXPECTED_AUDIENCE=authenticated
FRONTEND_ORIGINS=http://localhost:3000
FRONTEND_ORIGIN_REGEX=
DB_CONNECT_TIMEOUT_SECONDS=5
DB_STATEMENT_TIMEOUT_MS=25000
API_MAX_REQUEST_BYTES=5000000
API_DEFAULT_PAGE_SIZE=25
API_MAX_PAGE_SIZE=100
SOLVER_MAX_OPERATIONS=200
SOLVER_MAX_ORDERS=50
SOLVER_MAX_CANDIDATES=20000
SOLVER_MAX_HORIZON_MINUTES=10080
SOLVER_DEFAULT_TIME_LIMIT_SECONDS=20
SOLVER_HARD_TIME_LIMIT_SECONDS=50
SOLVER_DEFAULT_SEARCH_WORKERS=2
SOLVER_MAX_SIM_REPLICATIONS=10
SOLVER_MAX_RESPONSE_BYTES=8000000
MAX_ACTIVE_SOLVES_PER_USER=1
MAX_ACTIVE_SOLVES_PER_FACTORY=2
APP_DEFAULT_TIMEZONE=Asia/Kolkata
APP_CURRENCY=INR
DEMO_SEED_ALLOWED=true
DEMO_ADMIN_EMAIL=
DEMO_ADMIN_PASSWORD=
DEMO_PLANNER_EMAIL=
DEMO_PLANNER_PASSWORD=
DEMO_VIEWER_EMAIL=
DEMO_VIEWER_PASSWORD=
```

The backend secret key is optional for ordinary requests and used only for trusted invitation/bootstrap operations. Validate required configuration at startup without printing secrets.

## 6. Local development workflow

### Requirements

- Git;
- Node LTS;
- pnpm;
- Python 3.12;
- virtual environment tooling;
- Docker-compatible runtime;
- Supabase CLI;
- Vercel CLI only for deployment testing.

### First setup

Terminal 1:

```bash
git clone <repository-url>
cd <repository>/backend
supabase start
supabase db reset
cp .env.example .env
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
python scripts/bootstrap_admin.py
python scripts/seed_demo.py
uvicorn app.main:app --reload --port 8000
```

Terminal 2:

```bash
cd <repository>/frontend
corepack enable
pnpm install --frozen-lockfile
cp .env.example .env.local
pnpm dev
```

Use `supabase status` to obtain local API URL, publishable key and database address. Do not guess them in committed code.

### Daily schema workflow

```bash
cd backend
supabase migration new <descriptive_name>
# edit supabase/migrations/<timestamp>_<name>.sql
supabase db reset
python scripts/verify_schema.py
python scripts/export_openapi.py
```

### Remote schema workflow

```bash
cd backend
supabase login
supabase link --project-ref <project-ref>
supabase migration list
supabase db push --dry-run
supabase db push
```

Never run a linked database reset against production.

## 7. Authentication and authorization flow

### Login

1. User submits email/password to Supabase Auth through the frontend.
2. Supabase returns a session.
3. Cookie-aware SSR utilities persist/refresh the session.
4. Frontend calls `GET /api/v1/auth/me` with the access token.
5. FastAPI validates the token and returns profile, memberships and permitted factory contexts.
6. Frontend caches only non-secret display context.

### Protected request

1. Frontend obtains the current access token.
2. It sends `Authorization`, `X-Request-ID` and request content.
3. Backend validates token claims.
4. Backend loads active `profiles` row by `sub`.
5. Endpoint verifies membership for the path `factory_id`.
6. Role permission is checked server-side.
7. A factory-scoped service transaction executes.
8. Response echoes the request ID.

### Expired session

- Refresh at most once.
- A safe GET may retry after refresh.
- A mutation retries only when it has an idempotency key and no completed response was received.
- If refresh fails, clear session and return to login with a sanitized return path.

### Invite/bootstrap

- Public sign-up is disabled for the first release unless explicitly approved.
- Production invitations use a backend-only Supabase Auth Admin client.
- Local/demo users are created through trusted backend scripts.
- Passwords remain in Supabase Auth and are never stored in application tables.

## 8. Database connection architecture

### Local

Use the direct local PostgreSQL address from `supabase status`.

### Vercel production

Use the Supabase/Supavisor transaction-mode pooler for short-lived serverless requests.

Backend configuration must:

- create one module-level engine per warm runtime;
- use null or very small application-side pooling;
- disable prepared statements when required by the transaction pooler/driver;
- set connection and statement timeouts;
- rollback/close sessions on every path;
- avoid connections during long compute;
- never log the URL.

### Solve transaction separation

Required sequence:

1. authorize and read required data;
2. build canonical snapshot;
3. create a `SOLVING` run and commit;
4. release the DB connection;
5. run the pure scheduler;
6. independently validate the result;
7. open a new transaction;
8. lock/recheck run eligibility;
9. persist operations, metrics and final status atomically;
10. commit and append audit.

The same rule applies to simulation.

## 9. Schedule request flow

### Create schedule

1. Frontend submits the wizard payload with an idempotency key.
2. FastAPI verifies user, membership and planner/admin role.
3. Pydantic validates request shape.
4. Service loads factory-scoped orders, routing snapshots, machines, workers, skills, costs and calendars.
5. Backend expands calendars and converts time to integer offsets.
6. Backend creates canonical sorted JSON and SHA-256 input hash.
7. Domain validation checks limits and candidate feasibility.
8. Backend persists `SOLVING` metadata/snapshot and commits.
9. Baseline or CP-SAT module executes within limits.
10. Result validator checks identifiers, compatibility, precedence, no-overlap, calendars, frozen work and metrics.
11. Backend atomically persists the result and audit event.
12. API returns run ID, status and request ID.
13. Frontend retrieves the persisted run page.

### Reschedule

Additionally include:

- source run;
- current time;
- actual execution states;
- disruptions;
- interruption policy;
- repair mode;
- schedule-stability terms.

Completed work remains fixed. In-progress work follows the selected policy exactly.

### Simulation

- Persist/authorize the source schedule.
- Release DB before simulation.
- Derive deterministic replication seeds.
- Persist bounded interactive summary/detail.
- Keep large research outputs outside production DB.

## 10. API contract generation

1. Backend Pydantic models/routes define OpenAPI.
2. `python backend/scripts/export_openapi.py` creates deterministic JSON.
3. Frontend generates TypeScript types.
4. CI reruns generation and fails on Git diff.
5. Shared JSON fixtures validate important payloads in Python and TypeScript.
6. Breaking contract changes update documented schema/API versions.

## 11. CORS and browser communication

Backend must:

- allow `http://localhost:3000` locally;
- allow exact production origin;
- allow preview origins only through a narrow configured list/regex;
- allow `Authorization`, `Content-Type`, `X-Request-ID` and `Idempotency-Key`;
- reject wildcard production origins;
- not enable credential cookies unless the backend actually uses them;
- reject unexpected methods/headers.

Backend API authentication uses bearer tokens rather than frontend Supabase cookies.

## 12. Error and logging architecture

Standard error:

```json
{
  "error": {
    "code": "MACHINE_OPTION_MISSING",
    "message": "Operation OP-20 has no feasible machine-worker candidate.",
    "requestId": "uuid",
    "details": {"path": "/orders/3/operations/2"}
  }
}
```

Status conventions:

- `401`: missing/invalid/expired token;
- `403`: insufficient membership/role;
- `404`: factory-scoped resource hidden/not found;
- `409`: duplicate/version/idempotency/active-run conflict;
- `413`: file/body too large;
- `422`: field/domain/scheduling precondition;
- `429`: concurrency/rate limit;
- `500`: unexpected failure;
- `503`: Supabase Auth/database unavailable;
- `504`: controlled compute timeout with no result.

Structured logs include request ID, safe user/factory IDs, route, run ID, operation/candidate count, algorithm, status, duration and error code. Never log tokens, passwords, secret keys, DB URLs or complete sensitive snapshots.

## 13. Version and provenance

Every completed run records/returns:

- API/schema version;
- backend version;
- OR-Tools version;
- algorithm/objective version;
- database migration version;
- seed and search workers;
- time limit;
- status;
- objective value/bound when relevant;
- Git SHA/deployment ID when available;
- canonical input hash.

## 14. Vercel deployment model

### Frontend project

- root directory: `frontend`;
- framework: Next.js;
- install: `pnpm install --frozen-lockfile`;
- build: `pnpm build`;
- separate preview/production environment values.

### Backend project

- root directory: `backend`;
- runtime: FastAPI/Python;
- ASGI entry: `api/index.py` importing `app.main:app`;
- function duration/memory set from measured solver evidence;
- lean runtime requirements;
- pooled Supabase DB URL;
- no local persistent-file dependency;
- health/version/readiness endpoints.

### Early feasibility spike

Before the full UI:

1. deploy FastAPI health/version;
2. import OR-Tools and solve a three-job fixture;
3. connect to non-production Supabase and execute `select 1`;
4. validate a real test-user JWT;
5. call protected `/auth/me`;
6. record cold/warm timings, package size and errors;
7. remove any public development-only spike endpoint before release.

## 15. Dependency and repository policy

Before adding a dependency, review:

- existing/standard alternatives;
- Vercel compatibility;
- JS bundle/Python wheel size;
- native build requirements;
- maintenance/security status;
- license;
- correct frontend/backend ownership.

Automated checks fail when:

- deployable code appears under `apps/`;
- frontend imports backend paths or Python packages;
- frontend contains DB URLs, secret keys, SQLAlchemy or OR-Tools;
- backend imports frontend modules;
- forbidden legacy dependencies remain;
- more than one migration system is active;
- operational frontend code calls Supabase tables directly.
