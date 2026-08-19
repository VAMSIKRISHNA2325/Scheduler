# 12 — Supabase Setup, Authentication, Pooling and Migration Runbook

## 1. Purpose

This is the authoritative Supabase runbook for the project.

Supabase is used for:

- managed PostgreSQL;
- local PostgreSQL/Auth development through the CLI;
- email/password Auth;
- password reset/invitation flows;
- access-token JWTs;
- JWKS-based backend verification;
- Supavisor connection pooling.

The frontend does not use the Supabase Data API for operational tables in the first release. FastAPI owns all business data access.

## 2. Environments

Use:

| Environment | Purpose |
|---|---|
| Local Supabase CLI | daily development and CI |
| Hosted development | Vercel previews, shared testing |
| Hosted production | final demo/production |

Do not run automated tests against production. Do not share one mutable production database with development.

Record for every hosted environment:

- project reference;
- region;
- project URL;
- Auth site URL;
- allowed redirect URLs;
- publishable key;
- backend secret key name/owner;
- JWKS URL;
- JWT issuer/audience assumptions;
- transaction-pooler URL;
- backup strategy;
- Vercel project mappings.

Never commit actual credentials.

## 3. Local Supabase initialization

Run from the backend directory because DB infrastructure belongs to the backend:

```bash
cd backend
supabase init
supabase start
supabase status
```

Expected tracked structure:

```text
backend/supabase/
├── config.toml
├── migrations/
├── seed.sql
└── tests/
```

Expected ignored/local-only content includes CLI-generated temporary volumes/cache and `.env` values.

`supabase status` provides local:

- API URL;
- database URL;
- Studio URL;
- publishable/anon key;
- secret/service role key;
- email testing URL where configured.

Copy only public local values into `frontend/.env.local`. Put the DB URL and secret/admin values in `backend/.env` only.

## 4. Frontend Auth configuration

Required variables:

```text
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<publishable-key>
NEXT_PUBLIC_API_BASE_URL=https://<backend-domain>/api/v1
```

Install/use:

```text
@supabase/supabase-js
@supabase/ssr
```

Implement separate utilities for:

- browser client;
- server component/action/route client;
- cookie/session refresh middleware/proxy according to the supported Next.js convention.

Rules:

- use cookies through the SSR helper;
- use verified claims/current user for page protection;
- use the session only when the raw access token is needed for FastAPI;
- never authorize an application role from the session's embedded user metadata;
- never expose a secret key or DB URL;
- never use operational `supabase.from(...)` calls.

## 5. Backend Auth configuration

Required variables:

```text
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_PUBLISHABLE_KEY=<publishable-key>
SUPABASE_SECRET_KEY=<backend-only-secret-key>       # optional for ordinary traffic
SUPABASE_JWKS_URL=https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_JWT_ISSUER=https://<project-ref>.supabase.co/auth/v1
SUPABASE_EXPECTED_AUDIENCE=authenticated
```

The exact issuer/audience must be verified against a real non-sensitive development token and current project configuration. Do not silently guess production claims.

### JWT verifier requirements

1. parse bearer header strictly;
2. reject unsupported algorithms;
3. fetch/cache JWKS with bounded timeout;
4. choose key by `kid`;
5. refresh JWKS once when an unknown key ID appears;
6. verify signature;
7. verify expiry/not-before;
8. verify issuer;
9. verify expected audience/role configuration;
10. parse `sub` as UUID;
11. return a typed AuthContext;
12. never log token/JWT contents beyond safe claim identifiers.

If a legacy symmetric-signing project cannot support local JWKS verification, use a documented server-confirmed Supabase Auth verification path rather than embedding a browser-visible JWT secret. Record the decision and tests.

## 6. Application identity model

- Supabase Auth owns `auth.users` and credentials.
- `public.profiles.id` equals Auth `sub`.
- `factory_members` maps user UUID to factory and role.
- `membership_invites` records pending application access.
- email/display name are cached profile fields, not authorization sources.
- role changes take effect from DB on the next API request.

### Profile trigger

A migration may create a `SECURITY DEFINER` function and trigger on `auth.users` to create `profiles`.

Requirements:

- explicit safe `search_path`;
- no dynamic SQL;
- sanitized/fallback display name;
- normalized email;
- no role/factory assignment from arbitrary user metadata;
- idempotent behavior;
- reviewed ownership/privileges;
- integration test using local Supabase Auth.

Factory membership is assigned only through trusted admin/bootstrap workflows.

## 7. Sign-in flow

1. user opens frontend login;
2. frontend calls Supabase `signInWithPassword`;
3. generic error shown on failure;
4. session cookies stored/refreshed by SSR utilities;
5. frontend calls FastAPI `/auth/me` with access token;
6. backend verifies JWT;
7. backend loads profile/memberships;
8. no membership returns access-pending screen;
9. one membership selects it automatically; multiple memberships require selection;
10. frontend never stores role as an authorization credential.

## 8. Sign-out and expiry

Sign-out:

1. call Supabase sign out;
2. clear frontend app caches;
3. clear active factory context;
4. redirect to login;
5. do not call backend with stale token.

Expiry:

- refresh session at most once;
- retry a safe read once;
- retry mutation only with idempotency and uncertain/no response;
- clear/redirect when refresh fails;
- preserve only a sanitized same-origin return path.

## 9. Password recovery and invite flow

### Recovery

- frontend requests Supabase password reset email;
- redirect URL must be allowlisted;
- callback establishes recovery session;
- user enters new password;
- show generic request result to avoid email enumeration;
- no backend password endpoint or password table.

### Invitation

1. admin submits invite through FastAPI;
2. backend verifies admin role/factory;
3. backend creates pending invitation record;
4. backend uses Supabase Auth Admin with secret key;
5. invitation redirect is checked against exact allowlist;
6. accepted user obtains Supabase session;
7. backend/profile trigger ensures profile;
8. backend finalizes membership using invitation record;
9. invitation marked accepted;
10. audit event contains no token/link.

## 10. Database connection modes

### Local

Use the direct local PostgreSQL URL printed by `supabase status`.

### Production runtime

Use the Supabase/Supavisor transaction-mode pooler for Vercel serverless request traffic.

Typical properties:

- transaction-mode host from Supabase Connect dialog;
- port `6543` for shared transaction mode;
- many short-lived client connections;
- prepared statements are not supported in transaction mode.

Implementation requirements:

- use `DATABASE_URL` only in backend;
- SSL according to supplied connection string;
- SQLAlchemy `NullPool` or deliberately tiny pool;
- driver configuration disabling prepared statements where necessary;
- connect timeout;
- statement timeout;
- rollback/close in finally paths;
- no long idle transactions;
- no connection held during OR-Tools/SimPy;
- redact URL in logs/errors.

### Schema/administrative commands

Use the Supabase CLI linked project and its controlled connection behavior for migration operations. Do not create a separate application migration engine or Alembic URL. Direct/session connection may still be used manually for approved backup/diagnostic tools, but not as a second migration system.

## 11. SQLAlchemy engine/session pattern

Provide:

- one module-level engine per warm backend runtime;
- one session factory;
- request/service-scoped session dependency;
- explicit unit-of-work abstraction where useful;
- factory-scoped repositories;
- health/readiness bounded connection check;
- instrumentation without SQL parameter leakage.

Conceptual pattern:

```python
engine = create_engine(
    settings.database_url,
    poolclass=NullPool,
    pool_pre_ping=False,
    connect_args={...transaction_pooler_safe_options...},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)
```

Codex must confirm exact psycopg/Supavisor options against the installed versions during M1 and document them. Do not cargo-cult driver flags.

## 12. Migration workflow

### Create migration

```bash
cd backend
supabase migration new create_initial_application_schema
```

Edit:

```text
backend/supabase/migrations/<timestamp>_create_initial_application_schema.sql
```

### Apply locally

```bash
supabase db reset
```

This recreates local DB, applies migrations and runs `supabase/seed.sql` when configured.

### Review schema difference

```bash
supabase db diff --schema public
```

Generated SQL is reviewed before committing. Do not accept destructive or privilege changes blindly.

### Link development project

```bash
supabase login
supabase link --project-ref <development-project-ref>
supabase migration list
```

### Dry run and push

```bash
supabase db push --dry-run
supabase db push
```

### Production

Repeat against production only in a controlled release environment after:

- local reset/tests;
- development/staging application;
- code review;
- backup/rollback confirmation;
- exact project-ref verification.

Never run `supabase db reset --linked` against production.

## 13. Migration file standards

Every migration:

- has descriptive timestamped name;
- contains transaction-safe SQL when possible;
- uses explicit schema qualification;
- creates constraints/indexes with stable names;
- documents irreversible/destructive changes;
- sets safe `search_path` in security-definer functions;
- includes RLS/grants relevant to newly exposed tables;
- avoids broad grants;
- avoids production data assumptions;
- is append-only after shared deployment.

Do not edit applied migrations. Add a corrective migration.

## 14. Initial migration breakdown

Suggested files:

```text
<ts>_extensions_and_types.sql
<ts>_auth_profiles_and_memberships.sql
<ts>_calendars_and_resources.sql
<ts>_products_and_routings.sql
<ts>_orders_and_snapshots.sql
<ts>_schedules_metrics_and_disruptions.sql
<ts>_simulation_and_audit.sql
<ts>_indexes_immutability_and_helpers.sql
<ts>_rls_and_grants.sql
```

The implementation may combine them while preserving reviewability and dependency order.

## 15. RLS and grants

Because operational frontend access goes through FastAPI:

- enable RLS on application tables in exposed schemas;
- revoke broad privileges from `anon` and `authenticated`;
- do not add permissive operational policies;
- optionally permit narrow self-profile/self-membership reads only when truly used;
- never expose admin/secret key to browser;
- test RLS through real Supabase clients;
- still enforce all factory authorization in FastAPI.

Example intent, not copy-paste production SQL:

```sql
alter table public.machines enable row level security;
revoke all on table public.machines from anon, authenticated;
```

If backend connects as a privileged database role that bypasses RLS, application authorization is still the primary tenant boundary. RLS protects against accidental direct Data API exposure, not against bugs in privileged backend code.

## 16. Local Auth and database test setup

### Start/reset

```bash
cd backend
supabase start
supabase db reset
```

### Test-user setup

Use a trusted test/bootstrap script with the local secret key to create:

- admin;
- planner;
- viewer;
- access-pending user;
- user in a second factory.

Then create profiles/memberships through normal reviewed paths.

### Test categories

- sign-in and session refresh;
- real JWT validation;
- wrong issuer/audience/key/expiry;
- inactive profile;
- missing membership;
- role changes;
- cross-factory denial;
- anonymous/authenticated direct table denial;
- profile trigger;
- invite acceptance;
- seed idempotency;
- schema replay.

## 17. Safe demo bootstrap

Backend environment:

```text
DEMO_SEED_ALLOWED=true
DEMO_FACTORY_CODE=DEMO-JOBSHOP
DEMO_ADMIN_EMAIL=
DEMO_ADMIN_PASSWORD=
DEMO_PLANNER_EMAIL=
DEMO_PLANNER_PASSWORD=
DEMO_VIEWER_EMAIL=
DEMO_VIEWER_PASSWORD=
SUPABASE_URL=
SUPABASE_SECRET_KEY=
DATABASE_URL=
```

Commands:

```bash
python scripts/bootstrap_admin.py --dry-run
python scripts/bootstrap_admin.py
python scripts/seed_demo.py --dry-run
python scripts/seed_demo.py
```

Rules:

- environment gate;
- target-environment safety check;
- no password/token logging;
- no reset unless explicit flag;
- stable codes/idempotency;
- redacted output;
- post-seed feasibility verification;
- production demo credentials removed/rotated after setup where appropriate.

## 18. Hosted development project setup

1. create project;
2. select region close to Vercel/backend users;
3. configure Auth site URL to development frontend;
4. add local callback and approved Vercel preview URLs;
5. disable public sign-up when invite-only;
6. configure email/SMTP for shared testing if required;
7. obtain publishable key;
8. create backend secret key for named purpose;
9. confirm JWT signing/JWKS;
10. obtain transaction-pooler URL;
11. link CLI project;
12. run migration dry-run/push;
13. bootstrap test admin;
14. run DB/Auth/RLS smoke;
15. store values in Vercel development/preview environments only.

## 19. Production project setup

1. create separate production project;
2. verify project/organization/region;
3. configure exact production site/callback/recovery URLs;
4. remove stale preview/local URLs not needed;
5. configure email/SMTP and templates;
6. disable unwanted public sign-up;
7. confirm password/security/rate-limit settings;
8. create least-exposed backend secret key for invitations/bootstrap;
9. confirm JWKS and issuer;
10. obtain production transaction-pooler URL;
11. confirm backup/restore capability;
12. apply reviewed SQL migrations;
13. run schema/RLS verification;
14. invite/bootstrap initial admin;
15. remove bootstrap password variables;
16. deploy backend/frontend;
17. run full smoke;
18. record project ref/migration/deployment versions.

## 20. Vercel environment mapping

### Frontend project

Set:

```text
NEXT_PUBLIC_SUPABASE_URL
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
NEXT_PUBLIC_API_BASE_URL
NEXT_PUBLIC_APP_NAME
NEXT_PUBLIC_APP_ENV
NEXT_PUBLIC_DEFAULT_TIMEZONE
```

### Backend project

Set:

```text
DATABASE_URL
SUPABASE_URL
SUPABASE_PUBLISHABLE_KEY
SUPABASE_SECRET_KEY            # only when needed
SUPABASE_JWKS_URL
SUPABASE_JWT_ISSUER
SUPABASE_EXPECTED_AUDIENCE
FRONTEND_ORIGINS
FRONTEND_ORIGIN_REGEX
APP_ENV
APP_VERSION
API_PREFIX
DB/SOLVER/SIMULATION LIMITS
```

Do not share backend variables with the frontend project.

## 21. Verification scripts

`backend/scripts/verify_schema.py` should verify:

- DB connection;
- migration/version table presence;
- expected application tables;
- critical columns/types;
- expected indexes/constraints;
- RLS enabled;
- grants/policies match intended baseline;
- no password column in profiles;
- no orphaned membership/profile rows;
- optional demo counts;
- server/database version metadata safely.

`backend/scripts/check_auth.py` or tests should verify:

- JWKS retrieval;
- valid local/dev token;
- `/auth/me`;
- role membership;
- expired/invalid rejection.

No script prints secrets.

## 22. Troubleshooting

### Frontend login works but `/me` is 401

Check:

- access token actually attached;
- frontend/backend point to same Supabase project;
- issuer/audience correct;
- JWKS URL reachable;
- clock skew;
- token not refresh token.

### `/me` is 403 ACCESS_PENDING

Check:

- `profiles.id` equals Auth `sub`;
- profile trigger executed;
- membership exists and active;
- factory active;
- invitation finalized.

### Vercel DB connection failures

Check:

- transaction-pooler URL, not browser API URL;
- password encoding;
- SSL options;
- prepared statements disabled where required;
- no application pool explosion;
- environment variable scoped to backend;
- connection timeout/log redaction.

### Local reset fails

Check:

- Docker runtime;
- CLI version;
- migration order;
- raw SQL syntax;
- extension availability;
- Auth schema reference exists;
- safe function ownership/search path;
- no applied migration was edited inconsistently.

### RLS test unexpectedly reads data

Check:

- test is using publishable/authenticated client, not secret/service key;
- RLS enabled;
- table privileges revoked;
- no permissive policy;
- schema exposed as expected;
- JWT role.

## 23. Final Supabase acceptance checklist

- [x] local `supabase start` and `db reset` documented/passing;
- [x] migrations committed under `backend/supabase/migrations`;
- [x] no Alembic/Drizzle migration history;
- [x] Supabase Auth SSR login/recovery/invite implemented as scoped;
- [x] JWT verifier validates signature/issuer/audience/expiry/sub;
- [x] profiles and memberships use Auth UUID;
- [x] no application password hash;
- [x] transaction-pooler runtime tested on Vercel;
- [x] no DB transaction during solver/simulation;
- [x] RLS/grants versioned and tested;
- [x] frontend cannot directly access operational tables;
- [x] backend secret absent from frontend/logs;
- [x] development/production projects separated (`human-centric-scheduler-staging` vs. the
      `SCHEDULER` production project, both region `ap-southeast-1`);
- [x] migration dry-run/push evidence recorded;
- [x] admin bootstrap/invitation safe and idempotent;
- [x] final smoke and rollback information recorded.

All items above are now backed by real hosted evidence recorded in `docs/14_DEPLOYMENT_RECORD.md`
and `.agent/EXECPLAN.md` (cloud-completion session, 2026-08-10). Remaining gaps: no MCP tool exposes
Auth configuration or database-password reset (both were completed by hand in the Supabase dashboard
per exact instructions, then independently verified), and the workspace still has no `.git` metadata
so literal clean-clone evidence remains unavailable.
