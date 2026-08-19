# 14 — Production Deployment Record

## Release identity

Deployment date: 2026-08-10

Application version: `0.1.0`

OpenAPI SHA-256: `758dcaa7172bc8344531e7297affd658a85b1286dbd5037bd1184528e5cbb5eb`

This extracted workspace has no `.git` directory, remote or commit SHA. The deployments therefore
identify the release by application version, deterministic OpenAPI hash and Vercel deployment IDs.
No Git revision is invented.

## Vercel projects

| Application | Project root | Project ID | Production deployment | Production alias |
| --- | --- | --- | --- | --- |
| FastAPI backend | `backend/` | `prj_eow5A4SkCfaF5vsX4kdPuukdxvBK` | `dpl_9g34KWBCbZ5VYQQA4z22nJYy6iyL` | <https://human-centric-scheduler-backend.vercel.app> |
| Next.js frontend | `frontend/` | `prj_NDaRQ8vM0VJD7Lk41RsyMl3ZPiTz` | `dpl_9aGcQ9oxPkXBGKFnCADyAAnGhkfn` | <https://human-centric-scheduler-frontend.vercel.app> |

Both deployments were built by Vercel from source using the repository's configured root
directories. This replaced the failed prebuilt deployment whose output retained a build-machine
reference to `/vercel/path0/.env.local`. Local `.env.local` files were excluded from the upload;
Vercel project variables are the deployment configuration boundary.

The backend uses Python 3.12 and `backend/api/index.py`; its function duration is 50 seconds, equal
to the application hard limit and within the active plan. The frontend uses Next.js 16.3 and pnpm
11.21.0. No migration runs during either application build or API startup.

## Configured Vercel variables

Only names and non-secret values are recorded here. Hosted database/Auth values remain unset.

### Backend production

```text
APP_ENV=production
APP_VERSION=0.1.0
API_PREFIX=/api/v1
SUPABASE_EXPECTED_AUDIENCE=authenticated
SUPABASE_EXPECTED_ROLE=authenticated
FRONTEND_ORIGINS=https://human-centric-scheduler-frontend.vercel.app
DB_CONNECT_TIMEOUT_SECONDS=5
DB_STATEMENT_TIMEOUT_MS=25000
API_MAX_REQUEST_BYTES=5000000
SOLVER_DEFAULT_TIME_LIMIT_SECONDS=20
SOLVER_HARD_TIME_LIMIT_SECONDS=50
SOLVER_DEFAULT_SEARCH_WORKERS=2
SOLVER_MAX_SIM_REPLICATIONS=10
MAX_ACTIVE_SOLVES_PER_USER=1
MAX_ACTIVE_SOLVES_PER_FACTORY=3
APP_DEFAULT_TIMEZONE=Asia/Kolkata
APP_CURRENCY=INR
```

### Frontend production

```text
NEXT_PUBLIC_APP_NAME=Human-Centric Scheduler
NEXT_PUBLIC_APP_ENV=production
NEXT_PUBLIC_API_BASE_URL=https://human-centric-scheduler-backend.vercel.app/api/v1
NEXT_PUBLIC_DEFAULT_TIMEZONE=Asia/Kolkata
```

The frontend project must never receive `DATABASE_URL`, `SUPABASE_SECRET_KEY`, a transaction-pooler
URL or any private backend setting.

## Smoke evidence

- Backend `/api/v1/health/live` returns `200` and identifies `human-scheduler-backend` version
  `0.1.0`.
- Backend `/api/v1/version` returns deployment ID `dpl_5qPftCgJA9qufv2wnGLz8svYdRhE` and
  OR-Tools `9.15.6755`. `gitSha` is truthfully `null` because this workspace has no Git metadata.
- Backend readiness returns structured `DEPENDENCY_UNAVAILABLE` for database configuration.
- Backend `/api/v1/auth/me` returns structured `DEPENDENCY_UNAVAILABLE` for Supabase Auth
  configuration. This is fail-closed behavior, not a successful authenticated cloud smoke.
- Frontend `/login` returns `200` with HSTS, `DENY` framing, `nosniff`, a per-request nonce CSP and
  an exact `connect-src` for the production FastAPI alias.
- Frontend `/dashboard` returns `307` to `/login?configuration=missing` while public Supabase Auth
  settings are absent. It does not expose an unauthenticated application shell.

## Hosted Supabase — completed (2026-08-10, cloud-completion session)

Hosted Supabase is now configured and both Vercel projects are deployed against it. This section
records what was actually done and verified; no secret values appear below.

### Projects

| Environment | Project name | Project ref | Region | Status at creation/verification |
| --- | --- | --- | --- | --- |
| Production | `mr.vamsikrishna2004@gmail.com's Project` (org `SCHEDULER`) | `lbthjlxomlguhnhjqghk` | `ap-southeast-1` (Singapore) | `ACTIVE_HEALTHY`, genuinely empty (0 tables, 0 migrations, 0 Auth users) before migrations were applied |
| Staging | `human-centric-scheduler-staging` (org `SCHEDULER`) | `ozxawxzkxjgexiwmhqjz` | `ap-southeast-1` (Singapore) | `ACTIVE_HEALTHY`, created this session at $0/month on the free-tier project allowance |

The production project was not renamed: no MCP tool in the connected Supabase connector exposes a
project-rename operation, so it remains under its original display name. This is a recorded
capability gap, not an oversight.

### Migrations

All 8 append-only migrations through `20260810070000` were applied to **both** projects via the
pinned CLI (`npx supabase@2.113.0 db push --include-seed --db-url ...`), using the Supavisor
session-mode pooler connection (`aws-0-ap-southeast-1.pooler.supabase.com:5432`) because the direct
`db.<ref>.supabase.co` hostname does not resolve for these projects. `migration list` after push shows
every local version equal to its remote version on both projects. `backend/scripts/verify_schema.py`
passed against both: `24 tables/RLS, 6 machines, 10 workers, 5 products, 30 orders`.

### Auth configuration

Configured by hand in the Supabase dashboard (no MCP tool exposes Auth settings) per this record's
exact instructions, then independently verified:

- Production site URL `https://human-centric-scheduler-frontend.vercel.app`, redirect
  `/auth/callback`, public signup disabled, email provider enabled, password policy requires
  lower/upper/digit (minimum 8 characters).
- Staging site URL `http://localhost:3000` plus the exact Vercel per-project preview redirect
  pattern for this frontend project.
- Verification: `POST /auth/v1/signup` against both projects' real publishable keys returned
  `422 signup_disabled`. `GET /auth/v1/.well-known/jwks.json` returned a non-empty `keys` array
  with one active `ES256` key on both projects.

### Transaction pooler

Verified connectivity on the transaction-mode pooler (port `6543`, SSL required, `postgres.<ref>`
user) with prepared statements disabled and `NullPool` — matching the existing
`backend/app/db/engine.py` configuration exactly; no code change was required.

### Vercel environment variables (names/scopes only)

Backend Production: `DATABASE_URL` (sensitive, transaction pooler → production Supabase),
`SUPABASE_SECRET_KEY` (sensitive), `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWKS_URL`,
`SUPABASE_JWT_ISSUER` — all production Supabase values, layered on the existing 17 non-secret
Production variables from the original release.

Backend Preview: the same six variable names, pointed at the **staging** Supabase project, plus
`FRONTEND_ORIGINS`/`FRONTEND_ORIGIN_REGEX` scoped to this frontend project's Vercel preview alias
pattern.

Frontend Production: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (production
Supabase, non-sensitive — these values are intentionally public). Frontend Preview: the same two
names pointed at staging Supabase, plus `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_APP_ENV=preview`.

**Known limitation**: `NEXT_PUBLIC_API_BASE_URL` for Preview points at the stable production backend
alias rather than a dynamic per-deployment backend preview URL, since no separate staging Vercel
project exists yet.

### Production demo identities and administrator handoff

`scripts/seed_demo.py` was run against production with the documented safety gates
(`DEMO_SEED_ALLOWED=true`, `DEMO_SEED_ALLOW_PRODUCTION=true`, `DEMO_FACTORY_CODE=DEMO-JOBSHOP`) for
`mr.vamsikrishna2004@gmail.com` (ADMIN), `mr.vamsikrishna2004+planner@gmail.com` (PLANNER) and
`mr.vamsikrishna2004+viewer@gmail.com` (VIEWER) against factory `DEMO-JOBSHOP`. Postconditions were
independently verified in the database: 3 active memberships, 1 `FEASIBLE` schedule run (real EDD
engine output, independently validated before persistence), 132 scheduled operations, 4 disruption
scenarios. A password-recovery email was sent to the real administrator address
(`POST /auth/v1/recover` → `200`) so the owner sets their own permanent password; no administrator
password was ever printed, logged, or persisted anywhere by this process. All demo-seed gate
variables existed only inside short-lived subprocess environments and were never added to Vercel.

### Redeploy and readiness

Both projects were redeployed from source (clean staged copies, `.pytest_cache`/`.venv`/caches
excluded) after the new environment variables were added:

- Backend: `dpl_BrpBWXAcwAt6FgfTZHq93tivkPgD`, READY, aliased to
  `https://human-centric-scheduler-backend.vercel.app`. `/api/v1/health/ready` now returns
  `{"status":"ready","database":"available"}` — real hosted database connectivity, not
  `DEPENDENCY_UNAVAILABLE`. An invalid bearer token on `/api/v1/auth/me` still returns `401`.
- Frontend: `dpl_wUeiWvGFCWoEe3Js9FDpWLuG6BYP`, READY, aliased to
  `https://human-centric-scheduler-frontend.vercel.app`. `/dashboard` now redirects to
  `/login?next=%2Fdashboard` for anonymous visitors (previously `?configuration=missing`).

### Authenticated production smoke (real hosted evidence)

Direct HTTPS calls against the live deployed backend with freshly minted real hosted JWTs: planner
and viewer `/api/v1/auth/me` both returned the correct `DEMO-JOBSHOP` membership/role; planner read 6
machines and reloaded the persisted schedule; a viewer mutation attempt returned `403`; an
unauthenticated request returned `401`. A real Chromium browser (Playwright) signed in through the
live production login form, reached `/dashboard`, and survived a full page reload with the SSR
session intact.

One transient issue was found and explained, not hidden: the first browser run tripped the app's
error boundary. `mcp__claude_ai_Vercel__get_runtime_errors` showed the real cause —
`REQUEST_TIMEOUT` (504) because the backend serverless function's cold start exceeded the frontend's
8-second SSR fetch timeout on `/dashboard.rsc`. A direct API call to the same endpoint independently
returned a normal `200`, confirming this was a timing race, not a data or logic defect; the identical
browser run passed cleanly once the backend was warm. This cold-start-vs-timeout race is a recorded
residual risk, not a resolved one — see `.agent/EXECPLAN.md`.

Not re-exercised against the hosted environment this session (still backed by M13's local evidence
only): wrong-signature/issuer/audience/expiry rejection, inactive-membership denial, cross-factory
denial, CSV export, breakdown-preview/reschedule/simulation execution, Gantt/metrics rendering, and
logout.

## Vercel dashboard recommendations

The active team is on Vercel Hobby. "Build Multiple Deployments Simultaneously" requires paid
concurrent-build capacity, and Skew Protection is available on Pro/Enterprise. Neither was enabled
because doing so changes billing/plan scope. The current release mitigates the risks by deploying
the backend before the frontend from one reviewed contract version, using deterministic OpenAPI
drift checks and retaining previous deployments. If the owner approves an upgrade, enable both from
the project/team settings and redeploy the frontend.

References: [Vercel Skew Protection](https://vercel.com/docs/skew-protection) and
[Vercel build management](https://vercel.com/docs/builds/managing-builds).

## Navigation-latency deployment — 2026-08-11

Both production projects now have Fluid Compute enabled and their single Hobby function region set
to `sin1`, co-located with Supabase `ap-southeast-1`. The intent is also version-controlled in both
`vercel.json` files. Vercel's zero-config FastAPI builder initially ignored the source region while
the project default remained `iad1`; two READY deployments were inspected in `iad1`. After updating
the existing project setting, the final backend inspection reports `fastapi (47.43MB) [sin1]`, and
the final frontend inspection reports its inspected Next functions in `[sin1]`. Build-machine logs
still show `iad1`; that is the build location, not the runtime function location.

Production evidence after the final deployments:

- Backend first invocation: `/api/v1/health/live` 200 in 618.9ms (`bom1::sin1`).
- Frontend first invocation: `/login` 200 in 1230.6ms, sign-in content present (`bom1::sin1`).
- Warm backend liveness: 10/10 responses 200, p95 361.8ms (124.8-361.8ms).
- Warm database readiness: 10/10 responses 200/`database: available`, p95 207.1ms
  (163.3-207.1ms).
- `/api/v1/version` remains 200 and loads OR-Tools; anonymous `/api/v1/auth/me` remains 401;
  `/reset-password` is 200; anonymous `/dashboard` is 307 to `/login?next=%2Fdashboard`.

No authenticated performance claim is made. The environment did not contain temporary production
`E2E_*` credentials, so three-cycle desktop/mobile sidebar timing and the corresponding controlled
backend-log request-count audit remain credential-blocked. The repository contains a gated
`e2e/navigation-performance.spec.ts` that records raw evidence and enforces the 100ms feedback and
1.5s warm-p95 thresholds when an owner supplies temporary credentials through process environment
variables.

## Gantt visualization deployment — 2026-08-11

The machine/worker/reference-comparison Gantt redesign was deployed frontend-only after local
acceptance; the unchanged backend/OpenAPI/migrations were not redeployed. The clean source upload
contained 123 frontend files and excluded real `.env` files, dependencies, caches, local builds and
test artifacts. Production deployment `dpl_9aGcQ9oxPkXBGKFnCADyAAnGhkfn` is `Ready`, has immutable URL
<https://human-centric-scheduler-frontend-dp2bwbdqt.vercel.app>, owns the stable production alias,
and reports inspected Next functions in `sin1`.

Post-promotion public smoke passed: `/login` 200 with sign-in content/CSP/nosniff,
`/reset-password` 200, anonymous `/dashboard` 307 to `/login?next=%2Fdashboard`, and the unchanged
backend readiness endpoint 200 with `database: available`. Authenticated hosted schedule-detail and
comparison rendering were not claimed because no current temporary production planner password was
available. The authenticated local acceptance created a real 132-operation EDD schedule, verified
keyboard/ARIA marks and worker evidence, rendered desktop/mobile views, and compared two runs; its
final clean reset, 46 pgTAP assertions and schema verification passed.

## Brandimarte MK03 production seed — 2026-08-11

After a clean local acceptance (189 backend tests, exact schema reset, all 46 pgTAP assertions,
prefix-scoped seed/reset/idempotence checks, and persisted EDD plus CP-SAT solves), the separately
invoked MK03 loader was applied to production Supabase project `lbthjlxomlguhnhjqghk` through the
session-mode Supavisor pooler. MK03 data was not added to `supabase/seed.sql` or any migration.

Production verification passed with 1 calendar, 8 machines, 8 skills, 6 workers, 24 worker skills,
15 products, 150 product operations, 451 machine options, 150 skill requirements, 15 released orders
and 150 immutable order-operation snapshots. Every check was scoped through an `MK03-` code/name
prefix because the dataset shares `DEMO-JOBSHOP`; the persisted candidate count is exactly 1,353.
An idempotent rerun released 0 new orders and recognized all 15 as already released.

Persisted production EDD run `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd` is `FEASIBLE`: makespan 447
minutes, total tardiness 44 minutes, exact overtime 0 minutes, workload range 1,516 basis points,
exposure index 2,865 and estimated total cost 1,330,409 paise. These are generated schedule metrics,
not generalized performance claims. All database-password scratchpads were deleted immediately
after one-use reads and their absence was verified. After seeding, the production backend readiness
route returned HTTP 200 with `status: ready` and `database: available`, and the production frontend
login route returned HTTP 200.

### Authenticated hosted-browser verification — complete (2026-08-11)

A real headless-Chromium session signed in at `https://human-centric-scheduler-frontend.vercel.app/login`
with the existing production admin account and independently re-verified every claim above through
the rendered UI rather than trusting them. A first pass produced ambiguous results caused by the
verification script's own navigation-timing bugs (checking `page.url()` immediately after a `<Link>`
click, before the Next.js client-side route had committed, and checking the Gantt group before its
dynamically-imported Plotly chart had mounted); the script was corrected to wait explicitly on the
target URL and on element visibility, and re-run, before anything below was recorded as fact.

Observed directly:

- Login reached `/dashboard` (heading "Production planning, with people in the model."); reloading
  the page kept the session on `/dashboard` (no redirect to `/login`).
- `/orders` lists a link named exactly `MK03-O01`, resolving to `/orders/6a9b783b-837a-7901-f2e5-f28dbb9be251`.
  Opening it renders the `Routing snapshot` heading with 10 unique `MK03-OP-##-T##`-prefixed
  operation codes visible in the rendered text (sample: `MK03-OP-01-T11`, `MK03-OP-02-T09`,
  `MK03-OP-03-T08`), and the snapshot text contains both machine and skill references — i.e. the
  immutable snapshot is genuinely populated, not empty.
- `/schedules` lists a link named exactly `MK03 Tier 5 EDD`, resolving to
  `/schedules/a0f7c555-e7a6-4305-939c-9ee1b3aec0dd` — the identical run ID recorded above. The
  detail page's `<h1>` reads `MK03 Tier 5 EDD` and its status badge renders the text `Feasible`
  (CSS class `schedule-status-success`; the component maps the raw `FEASIBLE` enum to the
  title-case label `Feasible`, which is why a case-sensitive substring check for `FEASIBLE` on the
  page initially read false — a verification-script artifact, not a product defect, resolved by
  reading the badge element directly).
- On that run detail page: the `Machine Gantt` group (`aria-label="machine schedule Gantt chart"`)
  and the `Worker Gantt` group (`aria-label="worker schedule Gantt chart"`) both became visible; the
  `Operations` tab shows the `Scheduled operations` heading and a table with **exactly 150** body
  rows; the `Workload` tab shows the `Worker load, overtime, and exposure` heading.
- Zero browser console errors throughout. Zero failed network requests other than Next.js's own
  `<Link>` prefetch cancellations (`net::ERR_ABORTED` on `?_rsc=...` requests, which occur whenever a
  prefetched route is superseded by real navigation and are not user-visible failures); these
  benign aborts were explicitly excluded from the failed-request count, and no non-2xx/3xx response
  or genuine request failure was observed.

The password was supplied only via a one-use local file outside the repository, read once, deleted
immediately before the browser launched, held only in the child process environment for the duration
of the two verification runs, and never printed or logged. No production data was created, edited,
published, deleted, reset, reseeded, or rescheduled during this check.

### Production is now fully empty, including all users — 2026-08-12

Superseding the note directly below: at the owner's explicit, twice-confirmed instruction ("delete
everything including DEMO-JOBSHOP"), the factory row, all 3 Auth users/profiles/memberships, and all
24 audit log rows were deleted. The audit log required disabling the `audit_logs_append_only`
trigger for one transaction (the only way to remove the last references blocking the admin profile
and the factory row) — this was flagged to the owner as a materially different, normally-never-touched
protection before proceeding, and re-confirmed explicitly. Full account, including the exact
transaction order and independent post-commit verification, is in `.agent/EXECPLAN.md`, "Production
full wipe — all users and DEMO-JOBSHOP deleted, at owner's explicit request — 2026-08-12".

Production Supabase now has zero rows in every application table and zero Auth users. Public signup
remains disabled, so re-entry requires a trusted Admin API bootstrap plus recreating a factory row
(no self-service factory-creation path exists) before any membership can be attached.

### Removed at the owner's request — 2026-08-12 (superseded above)

At explicit user instruction ("clean every seeded data in the production"), all MK03 data described
above — including the persisted `MK03 Tier 5 EDD` run and two undocumented recovery/repair-comparison
runs discovered chained from it — was deleted from production in one reviewed, transactional teardown
(dry-run shown before executing; both immutability triggers disabled only for the transaction's
duration and independently confirmed re-enabled after commit). One additional machine/calendar set
not matching any seed convention was found, confirmed by the user as not their own data, and removed
too. Every operational table for `DEMO-JOBSHOP` is now `0`; only the factory row and the 3 real
Auth profiles/memberships remain — see `.agent/EXECPLAN.md`, "Production MK03 cleanup — 2026-08-12",
for exact counts, the discoveries made along the way, and a real incident (Vercel's `DATABASE_URL`
going stale mid-task after another password reset) that was diagnosed and fixed in the same session.
The Brandimarte MK03 dataset, parser, human-layer synthesis, and seeding/verification scripts remain
in the repository and can be re-applied at any time with `python scripts/seed_mk03.py`.

## Admin schedule-archive release - 2026-08-13

The schedule list now exposes `Delete selected` only to factory administrators and only when one
run is selected. Delete is deliberately implemented as the schema's protected `ARCHIVED` transition:
the run is unpublished and removed from active list/dashboard/detail/export/recovery views, while
its canonical input, solver outputs, metrics and audit evidence remain immutable. Active computes
are rejected with `409 SCHEDULE_ACTIVE`. No migration was needed or applied.

Backend deployment `dpl_FTQaRsvQJiKfrgkN6tgJaWoJ4Uw1` and frontend deployment
`dpl_Wi4tnYN8YcBB1Su53b2o1GSrYUX1` both reached READY and own their stable production aliases.
Independent probes confirmed backend readiness/database availability, `sin1` execution, the hosted
OpenAPI DELETE route, fail-closed anonymous deletion, valid frontend-origin DELETE CORS preflight,
frontend nonce CSP and anonymous dashboard protection. The hosted public Playwright suite passed 10
tests; 10 authenticated tests skipped because no temporary credentials were supplied. No production
schedule was deleted for verification.

## Gantt planning-day/hourly frontend release - 2026-08-13

The machine and worker Gantts now default to a factory-timezone planning-day overview and allow an
operator to switch to hourly ticks for a selected planning day. Persisted scheduling values remain
integer minute offsets; this is a presentation/filtering change only. No API contract, backend,
schema, migration or Supabase data changed.

Frontend deployment `dpl_GZyqMLw3U24DNupDoarcT5fdJ3oF` reached READY and owns
`https://human-centric-scheduler-frontend.vercel.app`. It was deployed from a scanned clean staging
root with nested `frontend/` source and no real environment file. Independent inspection confirmed
the production target and `sin1` function output. The stable `/login` route returned HTTP 200 with
nonce CSP and a `bom1::sin1` execution path; anonymous `/dashboard` returned HTTP 307 to the expected
login target; backend readiness remained HTTP 200 with `database: available` (request ID
`d0e85cfe-a8cb-416e-95b3-b5bca6b22bfc`). The hosted public Chromium suite passed 10 tests and
skipped 10 credential-gated tests. No authenticated production Gantt claim is inferred from those
skips; actual day/hour interaction was exercised in the local headless-browser acceptance fixture.

## Gantt phase-boundary correctness release - 2026-08-13

The reported apparent early processing start was traced to presentation: persisted assignments use
one reservation interval whose duration is setup plus processing, while the former chart coloured
that entire interval as an operation. The Gantt now renders a neutral hatched setup segment followed
by an order-coloured processing segment beginning at `start + setupMinutes`; hover, keyboard labels
and the Operations table expose setup start, processing start and end separately. Snapshot timestamp
conversion also rounds release/material/availability starts up and due/availability ends down when
seconds are present, preventing discrete-minute scheduling outside a real timestamp boundary. No
migration, contract change or production-data mutation was required.

Backend deployment `dpl_E3keaEXm77qaL6xU5tf8gVqdfVtU` and frontend deployment
`dpl_Hp4aftGmb6LLY5qHbwm6JAk6eMhQ` both reached READY and own their stable production aliases.
Independent inspection reports `sin1` function output for each. Backend readiness returned HTTP 200
with `database: available` (request ID `2d9e1b7f-e469-4645-947c-5b614601c373`); frontend `/login`
returned HTTP 200 with nonce CSP, and anonymous `/dashboard` returned HTTP 307 to the expected login
target. The hosted public Chromium suite passed 10 tests and skipped 10 credential-gated tests. A
local real-Plotly Chromium acceptance independently proved setup `[1440,1450)` and processing
`[1450,1550)` for the reported Day 2 pattern, with zero console errors; authenticated hosted Gantt
behavior is not inferred from the credential-gated skips.

## Recovery factory-date/time input release - 2026-08-13

Recovery Step 1 now asks for a synchronized planning day, calendar date and factory-local time
instead of requiring operators to calculate a minute offset. The frontend derives and discloses the
canonical minute sent to the unchanged recovery API, rejects times outside the source schedule's
planning horizon and refuses ambiguous/nonexistent daylight-saving minutes. No backend contract,
migration, Supabase data or schedule was changed.

Frontend deployment `dpl_2LqfG5qi2PUZ6bVm45TPyxZRYoxC` reached READY/production and owns
`https://human-centric-scheduler-frontend.vercel.app`. It came from a scanned 140-file clean staging
root with nested `frontend/` source and only `.env.example`; Vercel uploaded 139 files. Independent
inspection confirmed `sin1` function output. Stable `/login` returned HTTP 200 with nonce CSP;
anonymous `/dashboard` returned HTTP 307 to `/login?next=%2Fdashboard`; unchanged backend readiness
returned HTTP 200 with `database: available` (request ID
`9ad3caf0-60ea-4a76-9287-cf0c20c792d2`). The post-deployment public Chromium suite passed 10 tests
and skipped 10 credential-gated tests. A local real-browser fixture separately verified the changed
desktop/mobile interaction, 44px controls, synchronization and horizon blocking with zero console
errors; authenticated production recovery behavior is not inferred from the hosted skips.

## Layout-faithful loading-state release - 2026-08-13

The former authenticated fallback always displayed one heading block and three equal cards, even
when the destination used tables, wizards, split forms or the recovery console. Every one of the 20
authenticated leaf destinations now has a nearest loading boundary built from the same production
layout classes and container order as its loaded page. The recovery fallback specifically preserves
the heading, five-step strip, full workflow panel, factory-clock controls, evidence/count rows and
footer actions. Decorative surfaces remain data-free, one status is announced, and reduced-motion
is honored. No backend contract, migration, Supabase data or schedule changed.

Frontend deployment `dpl_3jTPPdUEd1z5dT4LDTpgBpavLXr1` reached READY/production and owns
`https://human-centric-scheduler-frontend.vercel.app`. It was built from a scanned 161-file staging
root containing nested `frontend/` source, no generated/test/cache output and only `.env.example`;
Vercel downloaded 160 files. Independent inspection confirmed `sin1` function output. Stable
`/login` returned HTTP 200 with nonce CSP and `bom1::sin1` execution; anonymous `/dashboard`
returned HTTP 307 to `/login?next=%2Fdashboard`; unchanged backend readiness returned HTTP 200 with
`database: available` (request ID `16f8d5e3-74e8-44f8-a8ee-da00ab084ff9`). The post-deployment
public Chromium suite passed 10 tests and skipped 10 credential-gated tests. A temporary local
fixture, removed before final build/deployment, independently compared the real recovery content and
skeleton at desktop/mobile widths with zero console errors; authenticated production skeleton
geometry is not inferred from the public skips.

## Post-login bootstrap loading release - 2026-08-13

The separate root loading boundary shown while Auth/factory context resolves after sign-in no longer
uses the obsolete centered line and three-card placeholder. Application paths now reserve the real
planner shell, top bar, dashboard heading, four-KPI strip and asymmetric readiness/action panels;
public account paths retain the two-panel authentication geometry. Both are data-free, responsive
and reduced-motion safe. No backend contract, migration, Supabase data or schedule changed.

Frontend deployment `dpl_AV9UKRH6UwaLCE4Udja6GbVJthgD` reached READY/production and owns
`https://human-centric-scheduler-frontend.vercel.app`. It was built from a scanned 162-file clean
stage containing nested `frontend/` source and only `.env.example`; Vercel downloaded 161 source
files. Independent inspection confirmed `sin1` function output. Stable `/login` returned HTTP 200
with nonce CSP; anonymous `/dashboard` returned HTTP 307 to `/login?next=%2Fdashboard`; unchanged
backend readiness returned HTTP 200 with `database: available` (request ID
`f45cfba9-03e3-49aa-a23a-2bc2e2843188`). Hosted public Chromium passed 10 tests and skipped 10
credential-gated tests. A removed local fixture separately verified exact 248px sidebar/76px topbar
geometry at desktop, shell collapse and zero overflow at 390px, reduced motion and zero console
errors; authenticated production bootstrap behavior is not inferred from the hosted skips.

## Rollback and database recovery

- Retain and promote the previous READY deployment from Vercel if an application rollback is
  necessary. Roll back backend and frontend together when their contract changes.
- Verify the promoted frontend points at a compatible backend API version before shifting traffic.
- Never edit or delete an applied migration. Prefer a forward corrective migration.
- Before a destructive/non-trivial database release, verify a Supabase backup and document the
  restore point. Restore only under the approved incident procedure and reconcile migration history
  afterward.
- Keep bootstrap/seed gates disabled during ordinary runtime and rotate/remove temporary bootstrap
  credentials after use.
