# 18 — Final Acceptance and Handoff

## Delivered

- Exactly two deployable roots: `frontend/` and `backend/`.
- Next.js App Router/strict TypeScript UI with Supabase SSR sessions and no operational table access.
- FastAPI/Pydantic/SQLAlchemy API with JWT verification, database memberships, roles, factory
  isolation, imports/exports, audit and structured errors.
- Eight append-only Supabase SQL migrations, 24 RLS-enabled tables, restrictive browser grants and
  deterministic local seed/bootstrap.
- Pure FCFS/SPT/EDD/Critical Ratio, OR-Tools CP-SAT, independent result validation, human/economic
  metrics, disruption recovery and SimPy execution.
- Complete setup/order/schedule/Gantt/compare/publish/export/disruption/simulation/admin UI journeys.
- Deterministic OpenAPI-to-TypeScript generation and CI drift protection.
- Security hardening: nonce CSP, exact CORS, request/compute bounds, PostgreSQL admission locks,
  refresh-once safe reads, no mutation replay and supply-chain audit.
- Reproducible smoke, normal, selected factorial and repair research outputs with generated analysis
  and hash manifest.
- User guide, seven-minute demo, deployment record, research report and limitations.

## Verification state

| Area | State | Evidence |
| --- | --- | --- |
| Frontend format/lint/type/unit/build | passed | M13/M15 ExecPlan evidence |
| Backend Ruff/mypy/pytest/coverage | passed | M13/M15 ExecPlan evidence |
| Local Supabase reset/migrations/pgTAP/schema | passed | 8 migrations, 46 pgTAP assertions, 24 tables |
| Auth/RLS/roles/factory isolation | passed locally | real local Auth/PostgreSQL smoke and 11 Playwright journeys |
| Contract drift | passed | OpenAPI and generated TypeScript hashes in ExecPlan |
| Target solver benchmark | passed as bounded evidence | 150 operations, 300 candidates, `FEASIBLE` at 20 seconds |
| Production Brandimarte MK03 dataset/schedule | proved, then removed at owner's request (2026-08-12) | exact prefix-scoped 15 orders/150 operations/451 options/1,353 candidates and a persisted FEASIBLE EDD run were seeded, then hosted-verified, then deliberately deleted; the capability is proven and the seed/verify scripts remain in the repo, but production currently holds none of this data — see deployment record |
| MK03 hosted authenticated rendering check | passed, historical | real Chromium session, production admin login, confirmed `/orders` → `MK03-O01` → routing snapshot with 10 `MK03-OP-##-T##` codes, and `/schedules` → run `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd` → `Feasible` badge, machine + worker Gantt, 150-row operations table, worker-load section; 0 console errors, 0 genuine failed requests. The underlying data was removed shortly after per the owner's instruction — this row proves the feature renders correctly when the data exists, not that the data exists now; see deployment record |
| Research outputs | passed | 354 method rows, 10 repair rows, analysis manifest complete |
| Backend Vercel source build/liveness/readiness | passed | production alias returns `database: available`; latest backend deployment `dpl_FTQaRsvQJiKfrgkN6tgJaWoJ4Uw1` |
| Frontend Vercel source build/security headers | passed | latest frontend deployment `dpl_AV9UKRH6UwaLCE4Udja6GbVJthgD`; nonce CSP and alias/public smoke passed |
| Admin selected-schedule deletion | passed and deployed | admin-only archived lifecycle transition, unpublication and audit; 208 backend + 129 frontend tests; hosted route/CORS/fail-closed smoke; no production data deleted for testing |
| Singapore Vercel/Supabase co-location | passed | backend and inspected frontend functions report `sin1`; Supabase is `ap-southeast-1` |
| Navigation-latency implementation/local checks | passed | request graph, single-query backend reads, lazy imports, loading/navigation accessibility; 163 backend tests |
| Production Gantt redesign/local acceptance | passed and deployed | 70 frontend tests; authenticated 132-operation desktop/mobile machine + worker + comparison browser flow; production public smoke passed in `sin1` |
| Gantt planning-day/hourly axis | passed and deployed | 130 frontend tests; real local desktop/mobile Plotly interaction with Day 1-Day 5 and 25 hourly ticks; 44px controls; deployment `dpl_GZyqMLw3U24DNupDoarcT5fdJ3oF` inspected READY in `sin1`; hosted public Playwright 10 passed/10 credential-gated skipped |
| Layout-faithful loading states | passed and deployed | nearest loading boundary for all 20 authenticated leaf routes; real recovery skeleton/content geometry at desktop and 390px mobile, no overflow, reduced-motion honored, 144 frontend tests; deployment `dpl_3jTPPdUEd1z5dT4LDTpgBpavLXr1` READY in `sin1` |
| Post-login bootstrap loading state | passed and deployed | root fallback now preserves planner shell/dashboard geometry while public Auth routes preserve the login split; desktop 248px sidebar/76px topbar, 390px no-overflow collapse, reduced-motion and zero-console-error browser evidence; 146 frontend tests; deployment `dpl_AV9UKRH6UwaLCE4Udja6GbVJthgD` READY in `sin1` |
| Hosted authenticated Gantt detail/comparison smoke | blocked on temporary credentials | deployment is Ready and public routes pass; no hosted visual claim inferred from local evidence |
| Hosted authenticated navigation p95/log audit | blocked on temporary credentials | gated desktop/mobile three-cycle Playwright spec is present; public health timings are not substituted for navigation evidence |
| Hosted Supabase Auth/PostgreSQL/pooler/migration smoke | passed | `docs/14_DEPLOYMENT_RECORD.md` and `.agent/EXECPLAN.md`, 2026-08-10 cloud-completion session |
| Literal Git clean clone/revision | blocked | extracted workspace has no `.git` metadata or remote |
| Manual assistive-technology review | external human check | checklist retained, not represented as automated |

## Credential-dependent release gate — complete (2026-08-10)

All six steps below were completed and independently verified; see `docs/14_DEPLOYMENT_RECORD.md`
and `.agent/EXECPLAN.md` for exact evidence (no secrets recorded in either file):

1. ✅ provisioned separate hosted production (`SCHEDULER` org, `ap-southeast-1`) and staging
   (`human-centric-scheduler-staging`, same region) Supabase projects;
2. ✅ configured exact Auth URLs/signup/password policy for both, verified black-box (signup-disabled
   probe, JWKS check);
3. ✅ reviewed `migration list`/`db push --dry-run` and applied the append-only chain to both projects
   (both started genuinely empty; no backup/rollback of pre-existing data was needed);
4. ✅ configured the backend transaction-mode pooler (port 6543, verified against
   `backend/app/db/engine.py`'s existing `NullPool`/no-prepared-statements settings) and frontend
   publishable Auth values for both Production and Preview scopes;
5. ✅ redeployed both projects and ran the authenticated admin/planner/viewer production smoke
   (real hosted JWTs, live API calls, a real Playwright browser session against production);
6. ✅ recorded the Supabase project refs, migration list, transaction-pooler and smoke evidence
   without secrets.

The earlier cold-start-vs-8-second-SSR-timeout race has been materially reduced: initial SSR failure
bounds remain 15 seconds, heavy scientific imports no longer occur on ordinary API startup, and both
function projects now execute in Singapore with the database. The final public first invocations
were 618.9ms (backend) and 1230.6ms (frontend), and warmed readiness p95 was 207.1ms. These are the
public probes actually measured; authenticated sidebar p95 still requires temporary credentials and
must not be inferred from them.

Skew Protection and additional concurrent-build capacity remain optional paid Vercel decisions. They
were not enabled without billing approval.

## Documentation index

- Architecture/repository: `docs/02_ARCHITECTURE_AND_REPO.md`;
- domain/database dictionary: `docs/03_DOMAIN_AND_DATABASE.md`;
- solver formulation and hard constraints: `docs/04_SOLVER_MODEL.md`;
- API/OpenAPI contract: `docs/05_API_CONTRACTS.md`;
- UI/accessibility: `docs/06_UI_UX_SPEC.md`;
- simulation/statistics: `docs/07_SIMULATION_AND_EXPERIMENTS.md`;
- validation/security/CI: `docs/08_TEST_SECURITY_DEPLOY.md` and
  `docs/13_SECURITY_RELEASE_CANDIDATE.md`;
- Supabase operations: `docs/12_SUPABASE_SETUP.md`;
- Vercel deployment/rollback: `docs/14_DEPLOYMENT_RECORD.md`;
- research results/limitations: `docs/15_RESEARCH_RESULTS.md` and
  `backend/research/DATA_DICTIONARY.md`;
- operating guide/demo: `docs/16_USER_GUIDE.md` and `docs/17_DEMO_SCRIPT.md`.

## Recommended future work

- Supply temporary production admin credentials through process environment variables, run the
  gated desktop/mobile navigation performance spec, and inspect backend logs for the same window.
- Supply a temporary current production planner credential through process environment variables and
  repeat the hosted authenticated Gantt schedule-detail/comparison smoke; do not store or print it.
- Calibrate processing, downtime, worker-availability, cost and exposure assumptions with governed
  shop-floor observations.
- Expand the selected design with more independent scenarios/replications and a scenario-level mixed
  model or robust hierarchical analysis.
- Add alternative-machine/sequence-dependent-setup research fixtures and validate against an
  industrial benchmark set.
- Perform the manual keyboard/screen-reader review and capture demo screenshots/video only when the
  final presentation owner requests them.
