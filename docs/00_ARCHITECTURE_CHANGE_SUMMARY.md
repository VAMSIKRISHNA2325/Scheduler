# 00 — Approved Architecture Change: Supabase and Explicit Frontend/Backend Folders

## 1. Decision

The implementation pack is restructured around two clear application folders:

```text
frontend/   # every frontend file
backend/    # every backend, database, scheduling and simulation file
```

Supabase replaces Neon and becomes the managed PostgreSQL and authentication platform.

This document overrides any previous pack assumption that used Neon, Drizzle, Auth.js, `apps/web`, `apps/solver`, a separately deployed solver, shared solver credentials or dual persistence ownership.

## 2. Exact replacements

| Previous design | Approved design |
|---|---|
| `apps/web/` | `frontend/` |
| `apps/solver/` | internal modules under `backend/` |
| Next.js domain Route Handlers | FastAPI routes/services under `backend/` |
| standalone solver HTTP service | in-process pure scheduling modules called by FastAPI |
| Neon PostgreSQL | Supabase PostgreSQL |
| Drizzle runtime ORM | SQLAlchemy 2 runtime persistence |
| Drizzle or Alembic migration history | Supabase CLI SQL migrations only |
| Auth.js credentials | Supabase Auth |
| application password hashes | Supabase-managed credentials; `profiles` contains no password |
| server-to-server solver secret | no solver network boundary |
| `packages/contracts` | backend OpenAPI plus generated frontend types |
| browser → Next.js API → solver | browser/Next.js → authenticated FastAPI |
| mixed data ownership | backend is the single operational data owner |

## 3. Frontend ownership

`frontend/` owns:

- Next.js App Router;
- React and strict TypeScript;
- Supabase browser/server authentication clients;
- auth callback and session refresh;
- application shell and role-aware navigation;
- forms and client validation;
- typed FastAPI client;
- tables, Gantt charts, heat maps and accessible alternatives;
- frontend unit/component/E2E tests.

It does not own SQL, business-table access, factory authorization, schedule feasibility, metric truth, import commits or persistence.

## 4. Backend ownership

`backend/` owns:

- FastAPI entrypoint and all business endpoints;
- Supabase JWT verification;
- profile, membership and role authorization;
- SQLAlchemy models/repositories/unit-of-work;
- canonical SQL migrations under `backend/supabase/migrations`;
- data validation and canonical schedule snapshots;
- FCFS, SPT, EDD and Critical Ratio baselines;
- OR-Tools CP-SAT scheduling;
- human-centric objective calculations;
- disruption recovery;
- SimPy simulation and research scripts;
- imports, exports, audit and immutable result persistence;
- OpenAPI generation;
- backend/database/solver tests.

The pure scheduling layer remains independent of FastAPI and SQLAlchemy even though it lives inside `backend/`.

## 5. Supabase ownership

Supabase owns:

- `auth.users`;
- password and account recovery;
- access/refresh tokens;
- PostgreSQL;
- local Auth/Postgres services through the CLI;
- connection pooling through Supavisor;
- optional Auth Admin invitation delivery.

The application owns `profiles`, `factory_members` and operational data.

## 6. Authentication path

```text
User signs in through Supabase Auth
        ↓
Next.js receives/refreshes the session through cookie-aware SSR helpers
        ↓
Frontend sends the access token as Authorization: Bearer ...
        ↓
FastAPI verifies signature and claims
        ↓
FastAPI loads profiles + factory_members from PostgreSQL
        ↓
Factory-scoped service executes the operation
```

User metadata and hidden browser state are never authoritative for application roles.

## 7. Database path

Runtime:

```text
FastAPI → SQLAlchemy/psycopg → Supavisor transaction pooler → Supabase PostgreSQL
```

Migration:

```text
backend/supabase/migrations/*.sql
        ↓
supabase db reset          # local/CI
supabase db push           # reviewed remote release
```

Do not add a second migration system. Do not run migrations during FastAPI import, cold start or an API request.

## 8. Vercel projects

Use one Git repository and two Vercel projects:

| Project | Root directory | Runtime |
|---|---|---|
| Frontend | `frontend` | Next.js |
| Backend | `backend` | FastAPI/Python |

The first deployment milestone must verify FastAPI, OR-Tools, JWT validation and Supabase pooled database connectivity in the actual Vercel runtime before the full interface is built.

## 9. Migration completion test

The old architecture is fully removed only when:

- no deployable `apps/` folders remain;
- no Neon dependency or environment variable remains;
- no Drizzle/Auth.js/application password code remains;
- no Alembic configuration/history remains;
- no separate solver URL or shared secret remains;
- all business routes are in FastAPI;
- all operational frontend calls use the typed FastAPI client;
- `supabase db reset` works from empty state;
- generated OpenAPI types are current;
- tests and Vercel builds pass.
