# Security and release-candidate verification

This record applies to release candidate `0.1.0`. It turns the threat model in
`08_TEST_SECURITY_DEPLOY.md` into explicit controls, evidence and residual risks. Exact command
outputs belong in `.agent/EXECPLAN.md`; this document describes what a reviewer must verify.

## Trust boundaries

1. The browser uses Supabase only to establish and refresh an SSR-backed Auth session.
2. The browser sends the short-lived access token to FastAPI as a bearer token. Mutations are never
   automatically replayed after a `401`.
3. FastAPI verifies the JWT signature and claims, then loads active profile, factory membership and
   role from PostgreSQL. Client role or user headers have no authority.
4. Every operational query starts with the authorized `factory_id`. Public application tables deny
   `anon` and `authenticated` Data API access through grants and RLS.
5. Solver and simulation inputs are complete immutable snapshots. PostgreSQL transactions finish
   before OR-Tools or SimPy starts, and independently validated results are persisted atomically.

## Threat-control matrix

| Threat                         | Implemented control                                                                                                                     | Verification                                                                                                                      |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Cross-factory access           | database-backed membership dependency and factory-scoped repositories                                                                   | real local Auth/API matrix covers list, detail, mutation, import, schedule, recovery, simulation, export and audit route families |
| Role escalation                | roles loaded from `factory_members`; viewer UI is read-only; audit is admin-only                                                        | header escalation unit test, API role matrix and admin/planner/viewer Playwright journeys                                         |
| Forged or stale token          | asymmetric JWKS verification of algorithm, key ID, issuer, audience/role, expiry, not-before and subject                                | focused JWT suite plus refresh-once/no-mutation-replay frontend tests                                                             |
| Secret leakage                 | publishable frontend values only; generic errors; structured allowlisted logs; repository and bundle scans                              | repository guard, production build inspection and error/log tests                                                                 |
| Browser injection              | per-request nonce CSP, `strict-dynamic`, no production `unsafe-eval` or script `unsafe-inline`, frame/object denial                     | CSP unit test and real production-response Playwright assertion                                                                   |
| Cross-origin request           | exact configured origins; wildcard and broad production regex rejected                                                                  | FastAPI CORS/config tests                                                                                                         |
| Oversized or expensive request | actual body-length guard, pagination and domain caps, solver time/worker limits, bounded simulation, per-user/factory compute admission | API limit tests, real PostgreSQL concurrency rejection, target benchmark                                                          |
| Spreadsheet injection          | bounded normalized CSV input; dangerous exported cell prefixes neutralized; safe fixed filenames and content types                      | CSV unit and authenticated persistence smoke                                                                                      |
| Invalid compute output         | independent schedule validation, recomputed metrics, atomic persistence and immutable completed history                                 | failure-injection tests and real invalid-result rollback smoke                                                                    |
| Broken audit evidence          | append-only factory audit records with actor, entity and request ID; bounded admin-only read                                            | database constraints, API role matrix and admin browser journey                                                                   |
| Sensitive worker monitoring    | minimal demo identity data; exposure described as a scheduling index, never a diagnosis; no biometric collection                        | UI copy, API schema and research-report review                                                                                    |

## Manual accessibility and responsive checklist

Run this checklist at 360 px, 768 px and desktop widths with the seeded planner and viewer accounts:

- [ ] reach the skip target, navigation, primary action, forms, charts' table alternatives and sign
      out using only the keyboard;
- [ ] visible focus never disappears behind sticky or overflow containers;
- [ ] login, schedule wizard and recovery errors are announced and identify the affected field;
- [ ] status is communicated with text/icons as well as colour;
- [ ] Gantt, comparison and simulation graphics have equivalent semantic tables;
- [ ] headings and landmarks form a useful screen-reader outline;
- [ ] zoom to 200% without losing actions or creating two-dimensional page scrolling;
- [ ] viewer-disabled actions explain the database-backed read-only role.

Automated Axe scans cover login, dashboard, schedules, disruptions and experiments and fail on
critical or serious WCAG A/AA findings. Automation does not replace the manual checklist.

## Release promotion checklist

- [x] repository, dependency and browser-bundle scans report no high-severity issue or secret;
- [x] frontend format, lint, strict typecheck, unit tests and production build pass;
- [x] backend Ruff, mypy, pytest with coverage, solver validation and benchmark pass;
- [x] migrations reset twice; schema parity, pgTAP RLS and local Auth/API smokes pass;
- [x] OpenAPI generation and TypeScript contract drift checks pass;
- [x] full admin, planner, viewer and accessibility Playwright suite passes;
- [x] exact migration versions, contract hashes, benchmark and commands are in the ExecPlan;
- [ ] cloud-only checks are either evidenced against the named environment or explicitly blocked.

## Residual risks

| Risk                                                          | Current treatment                                                                                                            | Promotion impact                                                    |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Hosted Supabase credentials are unavailable in this workspace | all Auth, PostgreSQL, migration and RLS behavior is proven against pinned local Supabase; exact hosted setup is documented   | blocks only hosted pooler, remote migration and hosted login checks |
| Workspace has no Git metadata                                 | deterministic contract/version endpoints and same-repository Vercel roots reduce drift; deployment record requires a Git SHA | blocks clean-clone and Git-triggered release provenance             |
| OR-Tools serverless dependency is large                       | bounded runtime, one in-process service and Vercel build/import smoke; offline research never enters requests                | monitor cold start and deployed function size on each release       |
| Vercel Hobby lacks concurrent builds and Skew Protection      | deploy backend then frontend from one reviewed release; run contract smoke between them                                      | paid recommendations require explicit billing approval              |
| Interactive statistics use at most ten replications           | UI labels assumptions and uncertainty; research conclusions use the offline paired pipeline                                  | never present an interactive sample as academic performance proof   |

No control in this record authorizes relaxing a hard scheduling constraint, accepting invalid solver
output, exposing a secret, or inventing an experiment result.
