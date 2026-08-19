# Start Here — Human-Centric Scheduler Codex Pack

## 1. Purpose

This pack tells Codex how to implement a complete major-project system:

**Integrated Human-Centric Production Scheduling and Dynamic Disruption Recovery Under Stochastic Shop-Floor Conditions**

The final prototype schedules machines and skilled workers, compares dispatching rules with CP-SAT optimisation, balances delivery and human workload, repairs schedules after disruptions, simulates stochastic execution and reports reproducible operational and economic results.

## 2. Final technology decisions

There is no Streamlit and no Neon.

```text
frontend/ — Next.js on Vercel
  - React + strict TypeScript
  - Supabase Auth through @supabase/ssr
  - typed FastAPI client
  - forms, tables, Gantt charts, comparisons and tests

backend/ — FastAPI on Vercel
  - Supabase JWT verification
  - profile, role and factory authorization
  - SQLAlchemy runtime persistence
  - Supabase CLI SQL migrations
  - imports, exports and audit trail
  - OR-Tools CP-SAT scheduling/rescheduling
  - SimPy simulation and research scripts

Supabase
  - PostgreSQL
  - Auth and JWTs
  - local development stack
  - Supavisor connection pooling
```

The browser uses Supabase for login/session handling only. All machines, workers, products, orders, schedules, disruptions, simulations, memberships and reports are read or changed through FastAPI.

## 3. Required repository shape

```text
repository/
├── AGENTS.md
├── README.md
├── .agent/
├── docs/
├── scripts/                  # cross-project checks only
├── .github/
├── frontend/                 # all frontend code and frontend tests
└── backend/                  # all backend, DB, solver and research code
```

Inside the implementation repository:

```text
frontend/
├── package.json
├── src/app/
├── src/components/
├── src/lib/supabase/
├── src/lib/api/
└── tests/

backend/
├── pyproject.toml
├── api/index.py
├── app/
├── supabase/
│   ├── config.toml
│   ├── migrations/
│   └── seed.sql
├── scripts/
├── research/
└── tests/
```

Do not reintroduce `apps/`, a shared deployable packages hierarchy, a separate solver service or a Next.js business API.

## 4. Explicit exclusions

- Streamlit;
- Neon;
- Drizzle;
- Auth.js/NextAuth credentials;
- Alembic;
- an application password-hash table;
- direct frontend SQL or operational `supabase.from(...)` calls;
- a solver shared secret;
- blockchain or LLM dependencies without a separately approved need;
- fabricated performance improvements.

## 5. How to use the pack

### Continuous implementation

1. Extract the pack into the repository root.
2. Open `MASTER_CODEX_PROMPT.txt`.
3. Paste it into Codex.
4. Let Codex begin with M0.
5. Review `.agent/EXECPLAN.md` after each milestone.

### Controlled implementation

Use one prompt at a time from `docs/10_PHASE_PROMPTS.md`. This is preferable when a professor, team member or reviewer wants to inspect each milestone before continuing.

### Existing repository

Codex must audit first. When older code uses `apps/web`, `apps/solver`, Neon, Drizzle, Auth.js or a separate solver service, follow `docs/11_SUPABASE_MIGRATION_CHECKLIST.md`. Preserve tested domain/solver work, move it into the approved folders, replace the infrastructure in stages and remove the obsolete path only after parity tests pass.

## 6. Architecture at a glance

```text
Browser / Next.js
   │
   │ Supabase login + bearer access token
   ▼
FastAPI backend
   ├── JWT verification and membership authorization
   ├── SQLAlchemy services/repositories
   ├── schedule snapshot builder
   ├── dispatching-rule schedulers
   ├── OR-Tools CP-SAT optimiser
   ├── disruption repair
   ├── SimPy execution simulation
   └── import/export/audit
   │
   ▼
Supabase PostgreSQL
```

Schema lifecycle:

```text
backend/supabase/migrations/*.sql
        │
        ├── local: supabase db reset
        └── remote: supabase db push
```

## 7. Documents in this pack

| File | Purpose |
|---|---|
| `AGENTS.md` | Repository-wide rules Codex must obey. |
| `frontend/AGENTS.md` | Frontend/auth/API/UI restrictions. |
| `backend/AGENTS.md` | Backend/database/solver restrictions. |
| `.agent/PLANS.md` | How to maintain an execution plan. |
| `.agent/EXECPLAN.md` | Complete milestone-by-milestone implementation plan. |
| `docs/00_ARCHITECTURE_CHANGE_SUMMARY.md` | Exact Neon-to-Supabase and repo-layout decision. |
| `docs/01_PRODUCT_SPEC.md` | Users, workflows, scope and acceptance behavior. |
| `docs/02_ARCHITECTURE_AND_REPO.md` | Detailed final tree, runtime flows and Vercel design. |
| `docs/03_DOMAIN_AND_DATABASE.md` | Supabase PostgreSQL schema and invariants. |
| `docs/04_SOLVER_MODEL.md` | Mathematical and algorithmic scheduling specification. |
| `docs/05_API_CONTRACTS.md` | FastAPI routes, payloads and error rules. |
| `docs/06_UI_UX_SPEC.md` | Page-by-page frontend specification. |
| `docs/07_SIMULATION_AND_EXPERIMENTS.md` | SimPy and research experiment design. |
| `docs/08_TEST_SECURITY_DEPLOY.md` | Quality gates, security and deployment. |
| `docs/09_SEED_IMPORT_EXPORT.md` | Demo data, CSV and exports. |
| `docs/10_PHASE_PROMPTS.md` | Prompts for individual Codex milestones. |
| `docs/11_SUPABASE_MIGRATION_CHECKLIST.md` | Safe conversion from the old architecture. |
| `docs/12_SUPABASE_SETUP.md` | Supabase local, Auth, pooling, migrations and release runbook. |
| `MASTER_CODEX_PROMPT.txt` | Single prompt to begin implementation. |

## 8. External resources eventually required

Cloud verification requires:

- a Git repository;
- a Vercel account;
- a development Supabase project;
- a separate production Supabase project or approved environment strategy;
- project URLs and publishable keys;
- a backend-only Supabase secret key for invitations/bootstrap when those features are enabled;
- Supabase PostgreSQL runtime connection string;
- Vercel project environment variables.

Codex must complete all code, tests, local Supabase setup, migration files, environment templates and deployment documentation before treating missing credentials as a blocker.

## 9. Minimum final demonstration

The examiner should be able to:

1. sign in;
2. open the demo factory;
3. inspect six machines, ten workers, skills, calendars, five products and thirty orders;
4. generate FCFS/EDD and human-centric schedules;
5. compare Gantt charts and KPIs;
6. introduce a machine breakdown or worker absence;
7. preview affected operations;
8. generate local and full recovery schedules;
9. review workload, tardiness, overtime and schedule-change metrics;
10. run a bounded stochastic simulation;
11. export a report with provenance;
12. see that viewer, planner and admin roles differ.

## 10. Definition of done

The project is complete only when:

- a clean clone can be installed through documented Windows and Unix-like commands;
- `frontend/` and `backend/` are the only deployable application roots;
- `supabase db reset` replays the complete SQL migration chain and RLS tests pass;
- Supabase Auth login/session refresh and JWT-protected FastAPI requests work;
- factory membership and cross-factory authorization tests pass;
- every baseline returns a feasible validated schedule or a structured diagnostic;
- CP-SAT returns a validated result with accurate status/provenance;
- human-centric metrics and objective contributions are transparent;
- required disruption-recovery modes work;
- simulation is reproducible;
- OpenAPI/type drift checks pass;
- frontend, backend, database, integration and E2E suites pass;
- both Vercel root-directory projects build and pass smoke tests when credentials exist;
- all claims in the final report trace to generated outputs.
