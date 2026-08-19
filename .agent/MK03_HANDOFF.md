# MK03 Production Dataset Handoff — 2026-08-11

## Current outcome

The Brandimarte MK03 implementation, local database acceptance, real local solver evidence,
production seeding, production verification, and production EDD persistence are complete.

Only one acceptance item remains: authenticate to the hosted frontend with the existing production
admin account and confirm that the new MK03 orders, immutable routing snapshot, persisted EDD
schedule, Gantt, worker evidence, and 150-operation table render. This is intentionally not claimed
without a real hosted session.

The production database must not be seeded again, reset, purged, or migrated as part of that check.

## Mandatory repository constraints

- MK03 rows never belong in `backend/supabase/seed.sql`.
- Every MK03 code/key uses the `MK03-` prefix.
- MK03 shares factory `DEMO-JOBSHOP` (`3cc30b88-9bee-0897-fefc-3c6567c12786`), so every MK03
  verification query scopes through a code/name prefix rather than `factory_id` alone.
- Never edit `backend/supabase/migrations/` for this dataset.
- Completed schedules, assignments, metrics, released routing snapshots, and audit logs are
  immutable. Never disable their protection triggers.
- Do not print, log, commit, or retain database/Auth passwords, bearer tokens, refresh tokens,
  secret keys, or complete database URLs.
- This extracted workspace has no `.git` metadata. `git status --short` fails with
  `fatal: not a git repository`; do not invent clean-clone or revision evidence.

## What was implemented

### Dataset and pure synthesis

- `backend/research/datasets/mk03/mk03.txt`
  - Brandimarte MK03 from SchedulingLab/fjsp-instances.
  - SHA-256:
    `0eb4b563ac5d635c0229769184ab8959f24cc78c725a1277a1e6a2d7bc7f4228`.
- `backend/research/datasets/mk03/LICENSE.fjsp-instances`
  - Vendored MIT licence.
- `backend/research/datasets/mk03/dataset_manifest.json`
  - Source/licence/hash, parsed dimensions, one-unit/one-minute rule, deterministic anchor,
    synthetic fields, non-synthetic benchmark fields, and derived budgets.
- `backend/app/research/fjsp/parser.py`
  - Strict whole-token-stream FJSP parser with truncation/surplus/range/duplicate/time validation.
- `backend/app/research/fjsp/human_layer.py`
  - Pure deterministic synthesis with frozen dataclasses and no HTTP/database imports.
  - 15 jobs, 8 machines, 150 operations, 451 machine alternatives, 15 archetypes.
  - 8 skills, 6 workers, 24 worker-skill rows, exactly 3 qualified workers per operation.
  - 1,353 scheduling candidates, below the 1,500 hard ceiling.
  - Cheapest-option work: 1,071 minutes; exposure: 2,672; regular capacity: 220 minutes/worker;
    derived risk limit: 490/worker.
  - Shared `MK03-CAL`, Asia/Kolkata, Monday-Saturday regular/overtime pattern.
  - Every operation code is also prefixed, for example `MK03-OP-01-T04`.
- `backend/tests/test_fjsp_parser.py`
  - 14 parser tests.
- `backend/tests/test_mk03_human_layer.py`
  - 12 invariant groups covering archetypes, qualification, candidates, code constraints,
    durations, due dates, capacity, exposure and calendar/order classification.

### Database writer and verification

- `backend/scripts/seed_mk03.py`
  - Explicit `MK03_SEED_ALLOWED` gate and separate production gate.
  - `--dry-run`, idempotent direct-SQL master data, and real `release_order()` service calls.
  - Deterministic PostgreSQL `md5(MK03-prefixed-key)::uuid` IDs except intentionally random
    immutable `order_operations.id` values produced by the real release service.
  - Prefix-safe reverse-FK reset works before completed schedules exist.
  - Reset now preflights and refuses when completed MK03 schedules exist because database triggers
    intentionally make their assignments/metrics immutable. Local cleanup then uses
    `supabase db reset`; hosted evidence is preserved.
- `backend/scripts/verify_schema.py`
  - Default seed count mode remains `exact`.
  - `at_least` supports additive local verification.
  - `skip` verifies schema, SQLAlchemy metadata, RLS, grants, unsafe columns, indexes and migration
    without requiring unrelated canonical demo business rows. MK03 production uses this because the
    controlled production purge intentionally left only the factory and memberships.
- `backend/scripts/verify_mk03.py`
  - Exact prefix-scoped counts and routing-snapshot checks.
  - Proves all 150 operations have exactly 3 currently qualified MK03 workers and the persisted
    candidate budget is exactly 1,353.
- `backend/scripts/run_mk03_tier5.py`
  - Sequential persisted EDD/CP-SAT evidence runner.
  - `--edd-only` for production smoke.
  - `--reuse-existing` validates and reuses the latest matching feasible run instead of creating a
    duplicate.
- `backend/README.md`
  - Warns to reset before pgTAP because canonical tests intentionally assert global seed counts.

### Records and safety

- `.agent/EXECPLAN.md` contains command-level discoveries, failures, fixes, local metrics, hosted
  counts, run IDs and credential cleanup evidence.
- `docs/14_DEPLOYMENT_RECORD.md`, `docs/18_FINAL_ACCEPTANCE.md`, and `CHANGELOG.md` contain the
  production MK03 record and bounded-result wording.
- `.gitignore` ignores `secrets/`.
- The temporary `secrets/` directory and every password scratchpad were deleted. The final boundary
  guard confirms only `frontend/` and `backend/` are application roots.
- `backend/supabase/seed.sql` and every file under `backend/supabase/migrations/` have zero `MK03`
  matches.

## Actual local evidence

Local MK03 exact verification:

- 1 calendar;
- 8 machines;
- 8 skills;
- 6 workers;
- 24 worker skills;
- 15 products and 15 released orders;
- 150 product operations and 150 immutable order operations;
- 451 machine options;
- 150 skill requirements;
- 1,353 candidates.

Idempotence: the second seed released 0 orders and recognized all 15 as already released.

Reset without completed schedules removed 978 prefix-scoped FK-bound rows, reseeded all rows, and
passed exact verification. Reset after completed schedules correctly refuses rather than weakening
immutability.

Real persisted Tier 5 results:

| Algorithm | Status | Solver wall | End-to-end | Gap | Candidates | Makespan | Exact overtime | Workload range | Tardiness |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| EDD | FEASIBLE | 0.000 s | 0.569 s | n/a | 1,353 | 447 min | 0 min | 3,606 bp | 44 min |
| CP-SAT | FEASIBLE | 50.037 s | 53.188 s | 0.985263466721617 | 1,353 | 512 min | 0 min | 3,378 bp | 1,225 min |

The CP-SAT result is a valid time-limited feasible result, not a performance/superiority claim.

Final local gates:

- Ruff: `All checks passed!`
- Ruff format: `117 files already formatted`
- mypy: `Success: no issues found in 111 source files`
- pytest: `189 passed in 4.58s`
- repository boundary guard: passed
- final clean Supabase reset: migration `20260810070000`, 24 tables/RLS
- pgTAP: 3 files, 46 assertions, `Result: PASS`
- MK03 isolation guard: no matches in canonical seed or migrations

## Actual production evidence

Production Supabase:

- project ref: `lbthjlxomlguhnhjqghk`;
- region: `ap-southeast-1`;
- factory: `DEMO-JOBSHOP`;
- final `verify_mk03.py`: 15 products, 15 released orders, 150 operations, 451 options and 1,353
  candidates;
- idempotent convergence: 0 newly released, 15 already released.

Persisted production EDD:

- run ID: `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd`;
- name: `MK03 Tier 5 EDD`;
- status: `FEASIBLE`;
- candidates: 1,353;
- makespan: 447 minutes;
- total tardiness: 44 minutes;
- exact overtime: 0 minutes;
- workload range: 1,516 basis points;
- exposure index: 2,865;
- estimated total cost: 1,330,409 paise.

The production workload range differs from local because local intentionally coexisted with the
canonical demo workers, while production had been purged and contains only the six MK03 synthetic
workers. The candidate count and core EDD result remain identical.

Public post-seed smoke:

- `https://human-centric-scheduler-backend.vercel.app/api/v1/health/ready` returned HTTP 200 with
  `status: ready` and `database: available`;
- `https://human-centric-scheduler-frontend.vercel.app/login` returned HTTP 200.

## Remaining work

Perform one non-mutating authenticated hosted-browser check. Do not create, publish, edit, delete,
reset, reseed or rerun a schedule.

Required observations:

1. Sign in at `https://human-centric-scheduler-frontend.vercel.app/login` with the existing
   production admin account `mr.vamsikrishna2004@gmail.com`.
2. Confirm the session reaches `/dashboard` and survives one reload.
3. Open `/orders`; confirm MK03 orders are visible, including `MK03-O01`.
4. Open one MK03 order and confirm the immutable `Routing snapshot` renders with MK03-prefixed
   operation codes and non-empty machine/skill snapshots.
5. Open `/schedules`; locate `MK03 Tier 5 EDD` / run
   `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd` and confirm `FEASIBLE`.
6. Open the run detail and confirm `Machine production timeline`, `Worker load`, the accessible Gantt
   group, and the Operations table. Confirm the table represents 150 scheduled operations.
7. Record browser console errors and failed network requests. Do not hide a failure.
8. Update `.agent/EXECPLAN.md`, `docs/14_DEPLOYMENT_RECORD.md`, and
   `docs/18_FINAL_ACCEPTANCE.md` with exact hosted evidence.
9. If an Auth password is unavailable, mark only this hosted authenticated rendering check blocked;
   production database and schedule acceptance remain complete.

Credential handoff if needed:

- Ask the user to create `D:\CREATIONS\Scheduler\secrets\prod_admin_pass.txt` containing only the
  existing admin Auth password. Never ask them to paste it into chat.
- Resolve and validate that exact path, read once, delete the file before launching the browser,
  keep the value only in the current process environment, and never print it.
- After the browser exits, clear the environment value. Verify the file is absent; verify the
  `secrets/` directory is empty, then remove that empty directory non-recursively so the root
  boundary guard passes.

## Kickoff prompt for Claude Code

```text
You are continuing the completed Brandimarte MK03 production-dataset task in this repository. Do
not re-plan or redo completed database work.

Before doing anything else, read in order and in full:

1. Root AGENTS.md
2. frontend/AGENTS.md
3. backend/AGENTS.md
4. .agent/PLANS.md
5. .agent/EXECPLAN.md, especially the section beginning "HANDOFF — Seed Brandimarte MK03" and its
   production updates
6. .agent/MK03_HANDOFF.md
7. Relevant sections of docs/14_DEPLOYMENT_RECORD.md and docs/18_FINAL_ACCEPTANCE.md

Then run `git status --short`; expect `fatal: not a git repository` because this extracted workspace
has no .git metadata. Verify, without displaying any secret, that no credential scratchpad currently
exists and that `backend/supabase/seed.sql` plus `backend/supabase/migrations/` contain no `MK03`
matches.

Treat these facts as authoritative and already complete:

- Production Supabase project `lbthjlxomlguhnhjqghk` is exactly seeded with 15 MK03 products, 15
  released orders, 150 operations, 451 machine options and 1,353 candidates.
- Production persisted EDD run `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd` is FEASIBLE with makespan 447,
  tardiness 44, exact overtime 0 and workload range 1,516 bp.
- Local Ruff/format/mypy/189 pytest tests, boundary checks, clean schema reset and all 46 pgTAP
  assertions passed.
- Password scratchpads were deleted; no production database password remains.
- Do not seed again, run --reset, migrate, publish a schedule, disable triggers, or mutate production.

Your only remaining task is a non-mutating authenticated hosted-browser verification:

1. Log into `https://human-centric-scheduler-frontend.vercel.app/login` using the existing admin
   email `mr.vamsikrishna2004@gmail.com` and a password supplied only through
   `D:\CREATIONS\Scheduler\secrets\prod_admin_pass.txt`.
2. If that file does not exist, stop and ask the user to create it with only the password; never ask
   them to paste a password into chat.
3. Read it once, delete it before browser launch, never print it, and keep it only in the child
   process environment.
4. Verify login/dashboard and session-after-reload.
5. Verify `/orders` contains `MK03-O01`; open an MK03 order and verify the immutable routing snapshot
   contains MK03-prefixed operations plus non-empty machine and skill evidence.
6. Verify `/schedules` contains `MK03 Tier 5 EDD`, open run
   `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd`, and verify FEASIBLE status, Machine production timeline,
   Worker load, accessible Gantt, and a 150-operation table.
7. Capture console errors and failed network requests. Do not mutate any production data and do not
   infer success from public health checks.
8. Clear the password environment value; confirm the file is absent; remove the verified-empty
   `secrets/` directory non-recursively; rerun the repository boundary guard.
9. Update `.agent/EXECPLAN.md`, `docs/14_DEPLOYMENT_RECORD.md`, and
   `docs/18_FINAL_ACCEPTANCE.md` with exact evidence. Mark only the authenticated hosted check blocked
   if the Auth credential is unavailable or invalid.
10. Report the exact routes/records observed, console/network result, files changed, commands run and
    remaining blocker. Do not claim any unobserved UI result.
```
