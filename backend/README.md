# Backend

FastAPI is the sole operational API. Scheduling and simulation modules are in-process, pure Python components and never query the database.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy app tests
pytest -q
uvicorn app.main:app --reload --port 8000
```

Database schema history lives only in `supabase/migrations`. Run migrations with the Supabase CLI; the application does not create or migrate schema at startup.

## Supabase schema, RLS, and controlled bootstrap

The append-only migrations create the full factory-scoped schema: Auth-linked profiles,
memberships/invitations, calendars/resources, immutable routing and order snapshots, schedule
provenance/operations/metrics, disruptions, bounded simulations and append-only audit summaries.
Every application table has RLS enabled. `anon` and `authenticated` have no direct operational table
privileges or permissive policies because browser data access goes exclusively through FastAPI.

The `auth.users` trigger creates only a normalized profile; it never trusts metadata for a role or
factory. The trusted `accept_membership_invite` database function locks a live pending invite,
matches the active profile email, creates/reactivates the membership and marks the invite accepted
in one transaction. Only backend database access can execute it. The table stores no invite token,
password or Auth session material.

Local migration and schema verification:

```powershell
npx --yes supabase@2.113.0 start
npx --yes supabase@2.113.0 db reset
npx --yes supabase@2.113.0 test db
python scripts/verify_schema.py
npx --yes supabase@2.113.0 migration list --local
```

Run `supabase db reset` before `supabase test db` if the separately invoked MK03 dataset has been
seeded locally; the pgTAP fixture intentionally asserts the global canonical `seed.sql` counts.

`supabase/seed.sql` is credential-free and deterministic: one labelled demo factory, three weekly
calendars with overtime, a MILL-01 maintenance exception, the six documented machines, ten
anonymized workers with varied skills, six skills, five documented 4–5-operation product routings and
thirty released orders with quantities in the 5–25 range and a 30/50/20 tight/medium/loose due mix.
Replaying it preserves the same stable IDs and business counts.

Login-capable demo users require explicit environment gates and the backend-only Auth Admin key:

```powershell
python scripts/seed_demo.py --dry-run
python scripts/seed_demo.py
python scripts/m8_local_auth_rls_smoke.py
```

The script creates/finds admin, planner and viewer identities, never resets an existing password
unless `--reset-password` is explicitly passed, assigns memberships and generates a feasible EDD
schedule through the real scheduling engine before storing four disruption scenarios. It validates
the result independently before persistence and is idempotent. Production also requires the separate
`DEMO_SEED_ALLOW_PRODUCTION=true` gate. `bootstrap_admin.py` provides a similarly gated single-admin
workflow for an existing factory.

For a hosted project, first verify the linked project reference and backup posture. Review only:

```powershell
npx --yes supabase@2.113.0 migration list
npx --yes supabase@2.113.0 db push --dry-run
```

Apply with `supabase db push` only from the controlled release environment after review. Never use
`db reset --linked`; migrations are never run by FastAPI startup or an HTTP request.

The Vercel project is `human-centric-scheduler-backend` with Git root directory `backend`.
`api/index.py` is Vercel's FastAPI entrypoint; no catch-all rewrite is required because Vercel
routes `/api/*` to that entrypoint while preserving the request path.

## Human-centric optimization contract

`POST /api/v1/schedules/optimize` accepts a complete immutable scheduling snapshot with
`algorithm: "CP_SAT"`. Built-in objective modes are `DELIVERY_FIRST`, `HUMAN_FIRST`,
`COST_FIRST`, `BALANCED`, and `RECOVERY`. `CUSTOM` requires seven explicit non-negative weights
that sum to 100. Hard feasibility constraints are identical across modes; only documented
objective coefficients change.

Every feasible optimized response returns `objectiveProvenance` containing the effective weights,
same-snapshot EDD baseline scales (with theoretical fallbacks for zero baseline components), integer
coefficients, raw components, and each weighted contribution. For example, the following arithmetic
is directly checkable in a response:

```json
{
  "objectiveProvenance": {
    "mode": "HUMAN_FIRST",
    "precision": 1000000,
    "scaleSource": "SAME_SNAPSHOT_EDD_BASELINE",
    "rawComponents": {"overtimeProxy": 10, "workloadRange": 1250},
    "coefficients": {"overtimeProxy": 500000, "workloadRange": 2000},
    "weightedContributions": {"overtimeProxy": 5000000, "workloadRange": 2500000}
  }
}
```

The excerpt is illustrative contract arithmetic, not an experiment result. Actual responses include
all seven objective components and metric definitions/units.

The overtime objective is the assigned-load excess above regular capacity. Reported exact overtime
instead uses overlap with calendar segments marked `OVERTIME`; both values are retained, and a
diagnostic identifies a difference. Workload is reported in basis points. Ergonomic exposure is a
scheduling index (`duration × risk category`), not a medical measurement.

Estimated costs are modelled values in integer paise: regular labour, exact-overtime labour, machine
busy time (setup plus processing), and order delay penalties. Each worker/category and machine
component is rounded to the nearest paise with halves rounded up, then the integer components are
summed. These estimates are not audited accounting costs.

## Disruption recovery

`POST /api/v1/schedules/reschedule` accepts a versioned `ReschedulingRequest` containing one complete
problem snapshot, its immutable `previousSchedule`, at least one disruption and a repair mode:
`LOCAL_REPAIR`, `FREEZE_WINDOW`, or `FULL_FUTURE`. `POST
/api/v1/schedules/reschedule/compare-strategies` runs local and full-future repair independently from
the same input and returns both, even when one is infeasible.

Machine breakdown/planned-maintenance and worker absence windows are subtracted as half-open future
calendar intervals. Material delay raises the order's readiness bound. Urgent and rework operations
must already be fully defined in the new snapshot and absent from the source assignments. Completed
work is immutable in every mode. Local repair freezes unaffected pending assignments; an infeasible
local scope returns `LOCAL_REPAIR_INFEASIBLE` and is never widened automatically.

An in-progress assignment intersected by resource unavailability requires an explicit policy.
`RESUME_REMAINING_AFTER_RECOVERY` requires and schedules the explicitly recorded
`remainingProcessingMinutes` on the same machine with no repeated setup; it never guesses remaining
work from planned timestamps. The interrupted source record is retained in
`executionHistory`. `RESTART_FULL_OPERATION_AFTER_RECOVERY` schedules the full operation duration.
`UNAFFECTED` is valid only when the disruption does not intersect the in-progress half-open interval.

Every returned change is computed against the source assignment and includes deterministic reason
codes plus an explanation containing only observable resource/start/end differences. Stability
counts and penalties must equal the CP-SAT `scheduleInstability` raw component. Strategy comparison
shows the single coefficient set used to score both results; recommendations are rule-based and do
not hide the alternative.

Setting `problem.diagnosticRelaxation` runs bounded, three-second diagnostic probes for extra
capacity, horizon extension, pending unfreezing and full-future movement after a standard infeasible
result. Probe schedules are never returned as accepted repairs; only feasibility/status diagnostics
are returned.

## Stochastic simulation and offline experiments

`POST /api/v1/simulations/run` accepts an already validated feasible/optimal schedule plus a bounded
simulation configuration. SimPy follows the planned machine and worker assignment, retains both
resources during an interruption, treats setup as deterministic and varies processing with the
selected deterministic, triangular or correctly parameterized lognormal distribution. Fixed
breakdowns, maintenance, worker absences and material delays are applied as half-open intervals;
rework uses its own random stream. Urgent/rework operations must already exist in the supplied
schedule rather than being invented during execution.

One request runs at most ten replications. The base seed deterministically derives separate scenario,
processing, rework and breakdown streams, and the response records every seed. Reported 95% intervals
use Student's t distribution and are omitted with an explicit warning for a single replication. The
comparison values are simulated observations against the supplied plan, not claims of general method
superiority.

Research experiments run offline and are not a Vercel request path. Install the research toolchain
and run the committed smoke configuration into a new output directory:

```powershell
python -m pip install -r requirements-research.txt
python scripts/run_experiments.py --config research/experiment-configs/smoke.yaml --output research/results/smoke
python scripts/run_experiments.py --config research/experiment-configs/smoke.yaml --output research/results/smoke --resume
python scripts/run_repair_experiments.py --config research/experiment-configs/repair.yaml --output research/results/repair
python scripts/analyze_experiments.py --input research/results/smoke/results.csv --deterministic-input research/results/selected-deterministic/results.csv --stochastic-input research/results/selected-stochastic/results.csv --repair-input research/results/repair/repair_results.csv --output research/results/analysis
```

The runner refuses an implicit overwrite; use `--resume` to append only missing scenario/method/
replication keys or `--force` deliberately. `results.csv` is tidy (one replication per row) and
`manifest.json` preserves the validated configuration hash, seeds, package versions, Git SHA when
available and completion state. `research/DATA_DICTIONARY.md` defines every field. Output directories
are generated evidence and should be reviewed before any selected results are committed.

The M15 selected evidence under `research/results/final/` is intentionally committed through a
narrow `.gitignore` exception. Its analysis manifest hashes all raw inputs, tables and script-created
SVG figures. The design and limitations are reported in `../docs/15_RESEARCH_RESULTS.md`; do not
generalize the synthetic-fixture findings to a real factory without observed-data calibration.
