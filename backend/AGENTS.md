# backend/AGENTS.md — Backend Instructions

## Scope

Everything under `backend/` belongs to the Python backend, database infrastructure, scheduling/simulation engines or research tooling. Do not place React or Next.js application code here.

## Required stack

- Python 3.12-compatible code;
- FastAPI and Pydantic v2;
- SQLAlchemy 2 and psycopg 3 for runtime persistence;
- Supabase Auth/JWT verification;
- Supabase CLI SQL migrations;
- Google OR-Tools CP-SAT;
- SimPy;
- pytest, Ruff and mypy.

FastAPI is the only operational API. Scheduling and simulation execute as internal modules, not as a separately deployed solver service.

## Authentication and authorization

- Accept ordinary users only through `Authorization: Bearer <Supabase access token>`.
- Validate token signature, key ID, expiry, issuer, expected audience/role and `sub`.
- Cache JWKS safely with refresh-on-key-miss; never disable signature verification.
- Load active `profiles` and `factory_members` after token validation.
- Use explicit permission dependencies for `ADMIN`, `PLANNER` and `VIEWER`.
- Do not trust email, browser role, `user_metadata`, `app_metadata` or a path `factory_id` without database membership validation.
- Restrict Supabase Auth Admin calls to explicit invite/bootstrap/offboarding services using a backend-only secret key.

## Persistence

- SQLAlchemy is for runtime queries and transactions.
- Canonical schema history is `backend/supabase/migrations`; do not add Alembic or call `Base.metadata.create_all()` in production.
- Run local migration tests with `supabase db reset`.
- Use the local direct connection for local development and Supavisor transaction mode for Vercel runtime.
- Configure transaction-pooler-compatible behavior, including disabling prepared statements where required.
- Use a short-lived SQLAlchemy session/unit of work and explicit commit/rollback.
- Factory-owned repositories require a verified factory scope. Prohibit unscoped list/update/delete helpers for tenant data.
- Never retain a database transaction while OR-Tools or SimPy executes.
- Immutable schedule/result rows are never updated except controlled status transitions before completion.

## Pure scheduling boundary

`backend/app/scheduling/` and pure simulation logic:

- must not import FastAPI, SQLAlchemy or Supabase clients;
- receive complete Pydantic/domain snapshots;
- return typed, serializable results;
- use integer-minute time and integer objective coefficients;
- validate input before model construction;
- validate output independently before persistence;
- distinguish solver statuses accurately;
- use deterministic ordering/tie-breaking and documented seeds;
- never fabricate a solution or silently relax a hard constraint.

## API and service rules

- Route functions handle HTTP only.
- Services handle authorization-aware use cases.
- Repositories handle persistence only.
- Return a stable error envelope and request ID.
- Use idempotency for schedule creation, rescheduling, simulation and import commit.
- Bound body/file sizes, operations, candidates, horizon, solve time, search workers, replications and response size.
- Release the DB connection before solving; reopen a new transaction to validate eligibility and persist results.
- Log structured metadata, not credentials or full sensitive snapshots.

## Migrations and RLS

- Migrations are timestamped, append-only SQL.
- Version tables, indexes, constraints, grants, RLS policies, triggers and helper functions together.
- Enable RLS on exposed application tables.
- Browser-facing `anon`/`authenticated` roles must not receive broad operational-table access.
- FastAPI authorization remains mandatory because the trusted backend connection may bypass browser RLS.
- Test anonymous access denial, authenticated direct-access denial and every cross-factory API path.

## Testing

Required tests include:

- JWT signature/issuer/audience/expiry/key-rotation behavior;
- inactive user and membership denial;
- cross-factory authorization;
- clean `supabase db reset`;
- schema/model parity checks;
- RLS/grant tests;
- seed idempotency;
- repository transaction behavior;
- baseline and CP-SAT feasibility;
- independent result validation;
- disruption policies;
- simulation reproducibility;
- CSV validation/injection neutralization;
- API idempotency/concurrency/limits;
- Vercel-compatible OR-Tools import and target benchmark.

Run Ruff, mypy, pytest, migration/RLS tests and the documented backend build/deployment smoke before completion.
