# 11 — Migration Checklist: Old Neon/`apps` Layout to Supabase/`frontend`–`backend`

Use this document only when Codex audits an existing repository that implements the earlier architecture. Do not create old files merely to follow this checklist.

## 1. Target state

```text
frontend/  → all Next.js, React, TypeScript, Supabase SSR Auth and frontend tests
backend/   → all FastAPI, SQLAlchemy, Supabase migrations, OR-Tools, SimPy and backend tests
Supabase   → Auth + PostgreSQL
Vercel     → one project rooted at frontend, one rooted at backend
```

FastAPI becomes the only business API. The separate solver service is folded into pure modules inside `backend/`. SQLAlchemy is used at runtime. Supabase SQL migrations are the only schema history.

## 2. Audit before moving files

Record exact findings in `.agent/EXECPLAN.md`:

```text
apps/web/
apps/solver/
packages/contracts/
Neon connection code
Drizzle schema and migrations
Auth.js/NextAuth credentials code
bcrypt/password_hash table
Next.js domain route handlers
solver client/URL/shared secret
Python scheduling modules and tests
existing PostgreSQL data and migration history
environment variables
Vercel project settings
CI/build scripts
uncommitted changes
committed secrets
```

For each area classify:

- retain unchanged;
- move;
- refactor;
- replace after parity tests;
- remove after replacement;
- external/manual migration required.

Do not delete useful solver/domain tests during the infrastructure conversion.

## 3. File mapping

| Old path/concept | New location | Action |
|---|---|---|
| `apps/web/app/...` | `frontend/src/app/...` | move/refactor UI only |
| `apps/web/components/...` | `frontend/src/components/...` | move |
| browser helpers | `frontend/src/lib/...` | retain only browser/UI concerns |
| Next.js business services | `backend/app/services/...` | rewrite in Python/FastAPI |
| Next.js database code | `backend/app/db/...` | rewrite with SQLAlchemy |
| `apps/solver/...` pure algorithms | `backend/app/scheduling/...` | move with tests |
| solver FastAPI entry | `backend/api/index.py`, `backend/app/main.py` | merge into authoritative API |
| `packages/contracts` | backend OpenAPI + generated frontend types | replace |
| Drizzle schema | Supabase SQL migrations + SQLAlchemy models | rewrite |
| Auth.js users/passwords | Supabase Auth + `profiles` | data migration |
| Neon URL | Supabase pooled runtime URL | replace |
| solver URL/secret | none | remove network boundary |
| old research scripts | `backend/research`/`backend/scripts` | move/update imports |

Use `git mv` when it preserves history and the source is structurally reusable. Use rewrite-and-delete when the ownership language/runtime changes.

## 4. Safe migration sequence

### 4.1 Freeze and baseline

1. create a migration branch;
2. record Git status and commit hash;
3. run all existing safe tests/builds;
4. export/snapshot current database schema and safe reference data;
5. save representative API/schedule fixtures;
6. record current deployed routes and environment-variable names;
7. scan for secrets and rotate any exposed credential before continuing.

### 4.2 Create final folders

1. create `frontend/` and `backend/`;
2. add nested `AGENTS.md`;
3. move Next.js UI code to `frontend/`;
4. move pure Python scheduling/simulation code to `backend/`;
5. update imports/config/test paths;
6. retain old deployable folders temporarily only while parity tests need them;
7. add a repository guard so no new work is added to old paths.

### 4.3 Merge backend ownership

1. scaffold FastAPI routing, config, errors and request IDs;
2. place pure solver code under `backend/app/scheduling`;
3. ensure pure modules do not import FastAPI/database code;
4. port business use cases from Next.js server code to FastAPI services;
5. port validation rules and preserve error semantics;
6. add SQLAlchemy repositories and unit of work;
7. call solver in-process after releasing DB transaction;
8. add independent result validation before persistence;
9. remove old solver HTTP client only after equivalent integration tests pass.

### 4.4 Replace contract package

1. make Pydantic/FastAPI the contract source;
2. export deterministic OpenAPI;
3. generate TypeScript types into `frontend/src/lib/api/generated`;
4. port frontend client to generated types;
5. add drift CI;
6. compare important old/new fixtures;
7. remove `packages/contracts` only after the build passes.

## 5. Database conversion

### 5.1 Create Supabase local project

From `backend/`:

```bash
supabase init
supabase start
supabase status
```

Commit `backend/supabase/config.toml`, migrations and safe seed. Do not commit generated secrets or local volumes.

### 5.2 Convert schema

1. inventory every Drizzle table, enum, index, FK, default and check;
2. map custom users to Supabase `auth.users` plus application `profiles`;
3. remove `password_hash` from application schema;
4. create `factory_members` and invitation tables;
5. write timestamped SQL migrations;
6. add Auth-profile trigger/function with safe `search_path`;
7. enable RLS and restrictive grants;
8. create matching SQLAlchemy models;
9. run `supabase db reset`;
10. compare schema against inventory;
11. add integration tests for every important constraint/index.

Do not introduce Alembic during conversion.

### 5.3 Live data migration when an existing Neon DB exists

Perform in a controlled environment:

1. take backup/export of source DB;
2. freeze writes or define a final synchronization window;
3. create target Supabase project;
4. apply reviewed Supabase migrations;
5. migrate factories, master data, orders, schedule history and audit with stable UUIDs where possible;
6. create/invite Supabase Auth users through the Admin API;
7. map old application user IDs to new Auth UUIDs;
8. populate `profiles` and update actor/member foreign keys through a verified mapping table;
9. never transfer old password hashes into public application tables;
10. reconcile counts, nulls, FKs, hashes and representative schedules;
11. run authorization/RLS tests;
12. preserve a migration manifest and redacted reconciliation report;
13. keep old DB read-only until acceptance/rollback window ends.

If user migration/password preservation is not supported by the chosen Auth route, require password reset/invitation rather than inventing credential conversion.

### 5.4 Remove old DB stack

After parity and data acceptance:

- remove Drizzle packages/config/generated migrations;
- remove Neon packages/URLs;
- remove application password code/table references;
- remove migration-on-start behavior;
- remove any second migration history;
- update CI to use local Supabase reset.

## 6. Authentication conversion

### Old

```text
email/password → Auth.js Credentials → password_hash → session
```

### New

```text
email/password → Supabase Auth → access/refresh session
access token → FastAPI JWT verification
sub → profiles → factory_members → role
```

Steps:

1. add `@supabase/supabase-js` and `@supabase/ssr` in frontend;
2. add browser/server clients;
3. add auth callback and cookie refresh;
4. port login/logout/recovery UI;
5. implement backend JWT verifier and AuthContext;
6. implement `/api/v1/auth/me`;
7. implement access-pending state;
8. port role-aware navigation;
9. implement backend-only invite/bootstrap client;
10. add wrong-signature/issuer/audience/expiry tests;
11. add role/membership/cross-factory tests;
12. remove Auth.js/bcrypt/application password code after end-to-end parity.

No frontend role decision is authoritative.

## 7. API conversion

### Old flow

```text
Browser → Next.js Route Handler → solver service → Next.js persistence
```

### New flow

```text
Browser/Next.js → bearer JWT → FastAPI
FastAPI → SQLAlchemy read/snapshot/commit
FastAPI → pure in-process scheduler
FastAPI → SQLAlchemy result persistence
```

Steps:

1. define `/api/v1` routes in FastAPI;
2. preserve documented resource/error semantics where useful;
3. implement typed frontend API client;
4. replace frontend calls one feature at a time;
5. add API parity tests/fixtures;
6. remove Next.js business route after its feature passes E2E;
7. remove solver URL/shared-secret config;
8. add CORS for exact frontend origins;
9. confirm DB transaction released during compute.

## 8. Environment-variable migration

Remove old values such as:

```text
NEON_DATABASE_URL
DATABASE_URL from frontend
AUTH_SECRET
AUTH_TRUST_HOST
SOLVER_API_URL
SOLVER_SHARED_SECRET
SOLVER_REQUIRE_AUTH
```

Frontend keeps only:

```text
NEXT_PUBLIC_APP_NAME
NEXT_PUBLIC_APP_ENV
NEXT_PUBLIC_API_BASE_URL
NEXT_PUBLIC_SUPABASE_URL
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
NEXT_PUBLIC_DEFAULT_TIMEZONE
```

Backend receives:

```text
APP_ENV
APP_VERSION
API_PREFIX
DATABASE_URL
SUPABASE_URL
SUPABASE_PUBLISHABLE_KEY
SUPABASE_SECRET_KEY              # only when required
SUPABASE_JWKS_URL
SUPABASE_JWT_ISSUER
SUPABASE_EXPECTED_AUDIENCE
FRONTEND_ORIGINS
FRONTEND_ORIGIN_REGEX
DB/SOLVER/SIMULATION LIMITS
```

Rotate any old secret that was copied into the wrong Vercel project or repository.

## 9. Vercel conversion

1. connect same Git repo to frontend Vercel project;
2. set root `frontend`;
3. set only frontend public variables;
4. connect same repo to backend Vercel project;
5. set root `backend`;
6. set backend Auth/JWT/pooler/limits;
7. verify FastAPI ASGI entry;
8. verify OR-Tools package/runtime limits;
9. deploy backend first;
10. run health/JWT/DB/small-solve smoke;
11. deploy frontend;
12. run login/E2E/RLS denial smoke;
13. remove obsolete Vercel projects/domains only after new deployment accepted.

## 10. CI conversion

Replace old workspace jobs with:

- frontend install/lint/typecheck/test/build;
- backend Ruff/mypy/pytest;
- local Supabase start/reset/DB/RLS tests;
- OpenAPI generation/frontend type drift;
- solver benchmark;
- Playwright;
- repository guard;
- secret/dependency scan;
- optional preview/deployment smoke.

Ensure CI fails on:

- deployable `apps/web` or `apps/solver`;
- `next-auth`, Auth.js credentials or bcrypt password-table implementation;
- Drizzle/Neon runtime packages;
- Alembic configuration;
- solver shared secret/URL;
- frontend DB URL/secret key;
- direct operational `supabase.from` calls;
- more than one API/persistence owner.

## 11. Parity matrix

Before deleting old implementation, record pass/fail for:

| Capability | Old evidence | New evidence |
|---|---|---|
| login/logout/session | | |
| profile/membership | | |
| admin/planner/viewer roles | | |
| machines/workers/skills/calendars | | |
| products/routings/orders | | |
| import preview/commit | | |
| baseline schedule | | |
| CP-SAT schedule | | |
| schedule persistence | | |
| comparison/Gantt | | |
| disruption preview/reschedule | | |
| simulation | | |
| export/audit | | |
| cross-factory denial | | |
| clean migration replay | | |
| Vercel build/deploy | | |

## 12. Final removal checklist

- [ ] useful code moved/refactored with tests;
- [ ] no deployable `apps/` directory;
- [ ] no `packages/contracts`;
- [ ] no Neon dependency/URL;
- [ ] no Drizzle schema/runtime;
- [ ] no Auth.js/NextAuth credentials;
- [ ] no application password hash;
- [ ] no Alembic configuration;
- [ ] no solver URL/shared secret;
- [ ] no Next.js business API;
- [ ] frontend uses Supabase only for Auth;
- [ ] FastAPI is the only business API;
- [ ] SQLAlchemy is runtime persistence;
- [ ] Supabase SQL is only migration history;
- [ ] `supabase db reset` passes;
- [ ] RLS/grant and cross-factory tests pass;
- [ ] both Vercel projects pass smoke;
- [ ] old cloud resources retired only after rollback window.
