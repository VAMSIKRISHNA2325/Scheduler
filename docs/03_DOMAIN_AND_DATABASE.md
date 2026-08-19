# 03 — Domain Model and Supabase PostgreSQL Specification

## 1. Domain vocabulary

### Factory

A data and authorization boundary representing one manufacturing unit.

### Machine

A capacity-one production resource. A machine may have a recurring calendar, maintenance exceptions and one or more compatible product-operation options.

### Worker

A capacity-one human resource with skills, calendar, cost, regular capacity, overtime limit and ergonomic-exposure threshold.

### Skill

A factory-defined capability such as cutting, lathe operation, milling, drilling, inspection or material handling. Skill levels are integers from 1 to 5.

### Product routing

An ordered set of operation templates required to manufacture a product. A routing version is copied into each released order so historical runs do not change when the product master is edited later.

### Operation

A precedence-constrained production task requiring one selected machine and one qualified worker.

### Machine option

A permitted machine for an operation with fixed setup minutes and run minutes per unit.

### Order

A request to produce a quantity of one product, with release, material-ready and due times.

### Schedule run

An immutable attempt to schedule a specific problem snapshot using one algorithm and parameter set.

### Disruption

An event that changes future resource or order availability after a schedule exists.

### Local repair

A reschedule that freezes completed work and most unaffected future work, moving only an affected set where possible.

### Full future reschedule

A reschedule that freezes completed and policy-protected in-progress work but permits all remaining operations to move.

## 2. General database conventions

- Supabase-hosted PostgreSQL for development/production;
- SQLAlchemy 2.x models and repositories in `backend/` for runtime persistence;
- timestamped SQL migrations in `backend/supabase/migrations` as the single schema authority;
- Supabase CLI for local reset, migration testing and remote push;
- UUID primary keys;
- snake_case names;
- UTC `timestamptz` timestamps;
- `created_at` and `updated_at` where records are mutable;
- immutable run/result tables receive `created_at` only;
- money stored as integer paise (`*_cost_paise`);
- duration stored as integer minutes (`*_minutes`);
- risk and skill levels stored as small integers with check constraints;
- soft deletion only where historical references require it; otherwise use `active` flags;
- all factory-owned tables include `factory_id` and indexes supporting factory scope;
- user-facing codes are case-normalized and unique within a factory;
- JSONB is used only for snapshots, calendar patterns, algorithm parameters and diagnostics, not as a substitute for core relational fields;
- the application never stores passwords, refresh tokens, access tokens or Supabase secret keys.

## 3. Enums

Codex should use PostgreSQL enums or text columns with equivalent check constraints. Migration compatibility is more important than stylistic preference.

### User role

- `ADMIN`
- `PLANNER`
- `VIEWER`

### Calendar segment kind

- `REGULAR`
- `OVERTIME`

### Calendar exception action

- `BLOCK`
- `ADD_REGULAR`
- `ADD_OVERTIME`

### Order status

- `DRAFT`
- `RELEASED`
- `IN_PROGRESS`
- `COMPLETED`
- `CANCELLED`

### Operation execution status

- `PENDING`
- `READY`
- `IN_PROGRESS`
- `COMPLETED`
- `BLOCKED`
- `CANCELLED`

### Schedule algorithm

- `FCFS`
- `SPT`
- `EDD`
- `CRITICAL_RATIO`
- `MACHINE_OPTIMIZED`
- `HUMAN_CENTRIC_OPTIMIZED`
- `LOCAL_REPAIR`
- `FREEZE_WINDOW_REPAIR`
- `FULL_RESCHEDULE`

### Schedule status

- `CREATED`
- `VALIDATING`
- `SOLVING`
- `OPTIMAL`
- `FEASIBLE`
- `INFEASIBLE`
- `TIME_LIMIT_NO_SOLUTION`
- `MODEL_INVALID`
- `FAILED`
- `ARCHIVED`

### Objective mode

- `DELIVERY`
- `WORKER`
- `COST`
- `BALANCED`
- `RECOVERY`
- `CUSTOM`

### Disruption type

- `MACHINE_BREAKDOWN`
- `WORKER_ABSENCE`
- `MATERIAL_DELAY`
- `URGENT_ORDER`
- `PLANNED_MAINTENANCE`
- `REWORK`

### Interruption policy

- `KEEP_RUNNING_IF_UNAFFECTED`
- `RESUME_REMAINING_AFTER_RECOVERY`
- `RESTART_FULL_OPERATION_AFTER_RECOVERY`

## 4. Tables

## 4.1 `factories`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `code` | varchar(32) | required, globally unique or unique after organisation scope |
| `name` | varchar(160) | required |
| `timezone` | varchar(64) | required, default `Asia/Kolkata` |
| `currency_code` | char(3) | required, default `INR` |
| `default_horizon_minutes` | integer | positive, default 4320 |
| `default_solver_limit_seconds` | integer | 1–50, default 20 |
| `regular_labour_multiplier_bp` | integer | default 10000 |
| `overtime_labour_multiplier_bp` | integer | default 15000 |
| `active` | boolean | default true |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained by app |

## 4.2 `profiles`

Application users authenticate through Supabase Auth. This table stores application profile and status only; it must never store a password, access token or refresh token.

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key; equals verified Supabase Auth `sub` |
| `email` | varchar(320) | lowercase cached identity, unique, required |
| `display_name` | varchar(160) | required |
| `active` | boolean | default true |
| `last_seen_at` | timestamptz | nullable |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

The migration references `auth.users(id)`. A reviewed `SECURITY DEFINER` function/trigger may create the application profile after an Auth user is created. It must set a safe `search_path`, sanitize metadata and use a deterministic fallback display name.

Historical actor references must not be erased by normal offboarding. Deactivate the profile and memberships, and disable/ban the Auth account rather than deleting provenance.

Email is a cached display/contact field, not an authorization source. The verified UUID and `factory_members` are authoritative.

## 4.3 `factory_members`

| Column | Type | Rules |
|---|---|---|
| `factory_id` | uuid | FK factories |
| `user_id` | uuid | FK profiles |
| `role` | enum | required |
| `active` | boolean | default true |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Primary key: `(factory_id, user_id)`.

## 4.3A `membership_invites`

This table records application authorization associated with a Supabase Auth invitation.

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK factories |
| `email` | varchar(320) | normalized lowercase |
| `role` | enum | required |
| `status` | varchar(24) | `PENDING`, `ACCEPTED`, `EXPIRED`, `REVOKED` |
| `invited_by_user_id` | uuid | required FK profiles |
| `auth_user_id` | uuid | nullable; filled when known |
| `expires_at` | timestamptz | required |
| `accepted_at` | timestamptz | nullable |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique active pending invite: `(factory_id, email)` through a partial unique index.

The backend-only Supabase Auth Admin client sends the invite. The table never stores invite tokens or password material.

## 4.4 `skills`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `code` | varchar(32) | required |
| `name` | varchar(120) | required |
| `description` | text | nullable |
| `active` | boolean | default true |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(factory_id, code)`.

## 4.5 `resource_calendars`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `name` | varchar(120) | required |
| `timezone` | varchar(64) | required |
| `weekly_pattern` | jsonb | validated by app schema |
| `active` | boolean | default true |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Canonical `weekly_pattern` example:

```json
{
  "monday": [
    {"start": "08:00", "end": "13:00", "kind": "REGULAR"},
    {"start": "14:00", "end": "17:00", "kind": "REGULAR"},
    {"start": "17:00", "end": "19:00", "kind": "OVERTIME"}
  ],
  "tuesday": [],
  "wednesday": [],
  "thursday": [],
  "friday": [],
  "saturday": [],
  "sunday": []
}
```

Validation rules:

- valid IANA timezone;
- valid `HH:mm` times;
- end after start;
- no overlapping segments within a day;
- `REGULAR` and `OVERTIME` may touch but not overlap;
- midnight-spanning shifts are split into two segments by the application.

## 4.6 `calendar_exceptions`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `calendar_id` | uuid | required FK |
| `action` | enum | required |
| `start_at` | timestamptz | required |
| `end_at` | timestamptz | required, greater than start |
| `reason_code` | varchar(64) | optional |
| `note` | text | optional |
| `created_at` | timestamptz | default now |

Examples: maintenance block, approved absence, holiday, extra overtime window.

## 4.7 `machines`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `machine_code` | varchar(32) | required |
| `name` | varchar(120) | required |
| `machine_type` | varchar(80) | required |
| `calendar_id` | uuid | required FK resource_calendars |
| `hourly_cost_paise` | integer | non-negative |
| `default_setup_minutes` | integer | non-negative, default 0 |
| `active` | boolean | default true |
| `notes` | text | nullable |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(factory_id, machine_code)`.

## 4.8 `workers`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `worker_code` | varchar(32) | required |
| `display_name` | varchar(120) | anonymised name allowed |
| `calendar_id` | uuid | required FK |
| `regular_capacity_minutes_per_day` | integer | positive |
| `max_overtime_minutes_per_day` | integer | non-negative |
| `hourly_cost_paise` | integer | non-negative |
| `risk_exposure_limit_per_day` | integer | positive |
| `active` | boolean | default true |
| `notes` | text | nullable, avoid sensitive data |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(factory_id, worker_code)`.

## 4.9 `worker_skills`

| Column | Type | Rules |
|---|---|---|
| `worker_id` | uuid | FK workers |
| `skill_id` | uuid | FK skills |
| `level` | smallint | 1–5 |
| `certified_until` | date | nullable |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Primary key: `(worker_id, skill_id)`.

Expired certifications are treated as unavailable when `certified_until` is earlier than the planning date.

## 4.10 `products`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `product_code` | varchar(32) | required |
| `name` | varchar(160) | required |
| `family_code` | varchar(32) | optional, used for future setup enhancements |
| `route_version` | integer | positive, incremented on routing edits |
| `active` | boolean | default true |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(factory_id, product_code)`.

## 4.11 `product_operations`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `product_id` | uuid | required FK |
| `sequence_no` | integer | positive |
| `operation_code` | varchar(32) | required |
| `name` | varchar(160) | required |
| `ergonomic_risk_score` | smallint | 1–5 |
| `notes` | text | nullable |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(product_id, sequence_no)` and `(product_id, operation_code)`.

The first release supports a simple chain by sequence number. A future DAG must use explicit precedence edges and a schema version change.

## 4.12 `operation_machine_options`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `product_operation_id` | uuid | required FK |
| `machine_id` | uuid | required FK |
| `setup_minutes` | integer | non-negative |
| `run_minutes_per_unit` | integer | positive |
| `active` | boolean | default true |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(product_operation_id, machine_id)`.

Candidate duration is:

`setup_minutes + run_minutes_per_unit × order quantity`

Reject candidate duration beyond the horizon or integer bounds.

## 4.13 `operation_skill_requirements`

| Column | Type | Rules |
|---|---|---|
| `product_operation_id` | uuid | FK product_operations |
| `skill_id` | uuid | FK skills |
| `minimum_level` | smallint | 1–5 |

Primary key: `(product_operation_id, skill_id)`.

A worker is qualified only when all required skills meet their minimum levels and relevant certifications are valid.

## 4.14 `orders`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `order_code` | varchar(40) | required |
| `product_id` | uuid | required FK |
| `quantity` | integer | positive |
| `release_at` | timestamptz | required |
| `material_ready_at` | timestamptz | required |
| `due_at` | timestamptz | required |
| `priority` | smallint | 1–5 |
| `late_penalty_paise_per_minute` | integer | non-negative |
| `status` | enum | required |
| `routing_version_snapshot` | integer | required |
| `routing_snapshot` | jsonb | required after release |
| `notes` | text | nullable |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(factory_id, order_code)`.

Validation:

- due time after release time;
- material-ready time may be after release but normally not after due; if after due, warn rather than reject;
- released orders require a complete routing snapshot;
- routing snapshot is immutable after release except through explicit order revision creating a new version.

## 4.15 `order_operations`

This table tracks execution state and the instantiated operation identity.

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `order_id` | uuid | required FK |
| `sequence_no` | integer | positive |
| `operation_code` | varchar(32) | required |
| `operation_name` | varchar(160) | required |
| `ergonomic_risk_score` | smallint | 1–5 |
| `machine_options_snapshot` | jsonb | required |
| `skill_requirements_snapshot` | jsonb | required |
| `execution_status` | enum | required |
| `actual_machine_id` | uuid | nullable |
| `actual_worker_id` | uuid | nullable |
| `actual_start_at` | timestamptz | nullable |
| `actual_end_at` | timestamptz | nullable |
| `remaining_minutes` | integer | nullable, non-negative |
| `created_at` | timestamptz | default now |
| `updated_at` | timestamptz | maintained |

Unique: `(order_id, sequence_no)`.

## 4.16 `schedule_runs`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `created_by_user_id` | uuid | required FK profiles |
| `source_schedule_run_id` | uuid | nullable self-FK |
| `name` | varchar(160) | required |
| `algorithm` | enum | required |
| `objective_mode` | enum | required |
| `status` | enum | required |
| `planning_start_at` | timestamptz | required |
| `horizon_minutes` | integer | positive |
| `schema_version` | varchar(20) | required |
| `algorithm_version` | varchar(40) | required |
| `objective_version` | varchar(40) | required |
| `solver_service_version` | varchar(40) | nullable until response |
| `ortools_version` | varchar(40) | nullable |
| `input_hash` | char(64) | required |
| `problem_snapshot` | jsonb | required |
| `parameters` | jsonb | required |
| `objective_weights` | jsonb | required |
| `solver_status_detail` | varchar(80) | nullable |
| `objective_value` | bigint | nullable |
| `best_bound` | numeric | nullable |
| `relative_gap` | numeric | nullable |
| `solve_time_ms` | integer | nullable |
| `random_seed` | integer | required |
| `search_workers` | integer | required |
| `warnings` | jsonb | default `[]` |
| `diagnostics` | jsonb | default `{}` |
| `error_code` | varchar(80) | nullable |
| `error_message` | text | nullable |
| `is_published` | boolean | default false |
| `created_at` | timestamptz | default now |
| `completed_at` | timestamptz | nullable |

Indexes:

- `(factory_id, created_at desc)`;
- `(factory_id, status)`;
- `(source_schedule_run_id)`;
- `(input_hash)`.

Do not enforce unique input hash; users may intentionally rerun with different solver seeds or limits.

## 4.17 `scheduled_operations`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `schedule_run_id` | uuid | required FK |
| `order_id` | uuid | required FK |
| `order_operation_id` | uuid | required FK |
| `machine_id` | uuid | required FK |
| `worker_id` | uuid | required FK |
| `sequence_no` | integer | required |
| `planned_start_minute` | integer | non-negative |
| `planned_end_minute` | integer | greater than start |
| `setup_minutes` | integer | non-negative |
| `processing_minutes` | integer | positive |
| `risk_score` | smallint | 1–5 |
| `is_frozen` | boolean | default false |
| `previous_machine_id` | uuid | nullable |
| `previous_worker_id` | uuid | nullable |
| `previous_start_minute` | integer | nullable |
| `machine_changed` | boolean | default false |
| `worker_changed` | boolean | default false |
| `start_shift_minutes` | integer | nullable |
| `reason_codes` | jsonb | default `[]` |
| `explanation` | text | nullable |
| `created_at` | timestamptz | default now |

Unique: `(schedule_run_id, order_operation_id)`.

Indexes:

- `(schedule_run_id, machine_id, planned_start_minute)`;
- `(schedule_run_id, worker_id, planned_start_minute)`;
- `(schedule_run_id, order_id, sequence_no)`.

## 4.18 `schedule_metrics`

One row per schedule run.

| Column | Type |
|---|---|
| `schedule_run_id` | uuid PK/FK |
| `makespan_minutes` | integer |
| `total_tardiness_minutes` | bigint |
| `weighted_tardiness_score` | bigint |
| `late_penalty_paise` | bigint |
| `on_time_orders` | integer |
| `total_orders` | integer |
| `on_time_rate_bp` | integer |
| `total_setup_minutes` | bigint |
| `total_processing_minutes` | bigint |
| `machine_utilisation_mean_bp` | integer |
| `machine_utilisation_max_bp` | integer |
| `worker_utilisation_mean_bp` | integer |
| `worker_utilisation_max_bp` | integer |
| `worker_utilisation_range_bp` | integer |
| `worker_utilisation_cv_bp` | integer nullable |
| `scheduled_overtime_minutes` | bigint |
| `risk_exposure_total` | bigint |
| `risk_exposure_max_worker` | bigint |
| `risk_exposure_excess` | bigint |
| `machine_changes` | integer |
| `worker_changes` | integer |
| `start_time_changes` | integer |
| `total_abs_start_shift_minutes` | bigint |
| `unaffected_operations_changed` | integer |
| `estimated_regular_labour_cost_paise` | bigint |
| `estimated_overtime_cost_paise` | bigint |
| `estimated_machine_cost_paise` | bigint |
| `estimated_total_cost_paise` | bigint |
| `created_at` | timestamptz |

Basis points use 10000 = 100%.

## 4.19 `disruptions`

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | primary key |
| `factory_id` | uuid | required FK |
| `source_schedule_run_id` | uuid | required FK |
| `created_by_user_id` | uuid | required FK |
| `type` | enum | required |
| `effective_start_at` | timestamptz | required |
| `effective_end_at` | timestamptz | nullable according to type |
| `machine_id` | uuid | nullable |
| `worker_id` | uuid | nullable |
| `order_id` | uuid | nullable |
| `order_operation_id` | uuid | nullable |
| `payload` | jsonb | validated by type-specific schema |
| `interruption_policy` | enum | nullable |
| `note` | text | nullable |
| `created_at` | timestamptz | default now |

Type-specific checks are enforced in application validation because several nullable foreign keys are involved.

## 4.20 `simulation_runs`

| Column | Type |
|---|---|
| `id` | uuid PK |
| `factory_id` | uuid FK |
| `schedule_run_id` | uuid FK |
| `created_by_user_id` | uuid FK |
| `scenario_name` | varchar(160) |
| `config` | jsonb |
| `base_seed` | integer |
| `replications` | integer |
| `status` | varchar(40) |
| `summary_metrics` | jsonb |
| `raw_result_location` | text nullable |
| `started_at` | timestamptz |
| `completed_at` | timestamptz nullable |
| `error_message` | text nullable |

Interactive raw replication detail can be stored in JSONB when small. Large research results remain outside the production database and are imported as summaries.

## 4.21 `audit_logs`

| Column | Type |
|---|---|
| `id` | uuid PK |
| `factory_id` | uuid nullable |
| `user_id` | uuid nullable |
| `action` | varchar(80) |
| `entity_type` | varchar(80) |
| `entity_id` | uuid nullable |
| `request_id` | uuid nullable |
| `summary` | jsonb |
| `created_at` | timestamptz |

Do not store secrets, full password records or full schedule snapshots in audit summaries.

## 5. Required foreign-key behaviour

- master data referenced by released orders should normally use `RESTRICT` on deletion and be deactivated instead;
- schedule runs and scheduled operations use `RESTRICT` or controlled cascade only when deleting a complete non-production demo factory;
- deleting a user must not delete historical runs; deactivate the user instead;
- calendar deletion is restricted while assigned;
- product routing edits increment version and never mutate order snapshots.

## 6. Factory-scope authorization invariant

Every service query begins with an authorized factory ID derived from the session membership, not from an untrusted request alone. For every entity ID submitted by the browser, the server verifies that the entity belongs to the active factory.

## 7. Supabase Auth, grants and RLS policy

### Auth ownership

- Supabase Auth owns credentials, password recovery, access tokens and refresh tokens.
- Application tables store only the verified Auth UUID and profile/membership data.
- Frontend code never receives `SUPABASE_SECRET_KEY` and never writes membership directly.

### Backend identity

The backend accepts identity only after validating signature, issuer, audience/role, expiry and `sub`. The `sub` maps to `profiles.id`. Factory authorization is loaded from `factory_members` for every protected request.

### Direct browser data access

The first release uses Supabase in the frontend only for Auth. Application data is available through FastAPI. Therefore:

- enable RLS on all application tables in exposed schemas;
- revoke unnecessary privileges from `anon` and `authenticated`;
- do not add broad browser CRUD policies for operational tables;
- any policy allowing self-profile or self-membership reads must be narrow, explicit and tested;
- the trusted backend connection uses parameterized SQLAlchemy queries and enforces factory scope;
- cross-factory API tests remain mandatory even though RLS provides defence in depth.

### Secret-key use

The backend-only Supabase secret key may be used for explicit Auth Admin actions such as invite, demo-user bootstrap or offboarding. It is not the ordinary database authorization mechanism and never appears in frontend variables, responses, logs, snapshots or exports.

## 8. Order routing snapshot format

Canonical example:

```json
{
  "schemaVersion": "1.0",
  "productCode": "P-100",
  "productName": "Shaft Assembly",
  "routeVersion": 3,
  "operations": [
    {
      "sequenceNo": 1,
      "operationCode": "CUT",
      "name": "Raw cutting",
      "riskScore": 2,
      "machineOptions": [
        {
          "machineId": "uuid",
          "machineCode": "CUT-01",
          "setupMinutes": 10,
          "runMinutesPerUnit": 4
        }
      ],
      "skillRequirements": [
        {"skillId": "uuid", "skillCode": "CUTTING", "minimumLevel": 2}
      ]
    }
  ]
}
```

Sort arrays by sequence, machine code and skill code before hashing.

## 9. Canonical problem snapshot requirements

The snapshot stored in `schedule_runs.problem_snapshot` must contain all information needed to reproduce the solve without current master tables:

- factory timezone and cost assumptions;
- planning start and horizon;
- machine identities, costs and expanded availability intervals;
- worker identities, skills, costs, capacities, exposure limits and expanded availability intervals;
- order identities, quantities, release, material-ready, due, priority and penalty;
- instantiated operation identities and candidate machine-worker assignments;
- prior schedule assignments for rescheduling;
- disruption overlays;
- objective configuration;
- solver parameters;
- schema versions.

The backend problem builder should create a canonical sorted JSON representation before hashing.

## 10. Database migration order

Canonical migrations are timestamped SQL files under `backend/supabase/migrations`.

Recommended initial order:

1. required Supabase-supported extensions;
2. enums or text check constraints;
3. timestamp/update helper functions;
4. factories;
5. profiles linked to `auth.users`;
6. Auth-user-to-profile trigger/function;
7. memberships and membership invitations;
8. calendars;
9. machines, skills, workers and worker skills;
10. products and routing tables;
11. orders and order-operation snapshots;
12. schedule runs and scheduled operations;
13. schedule metrics;
14. disruptions and simulations;
15. audit logs;
16. indexes, partial uniqueness and immutable-data guards;
17. RLS enablement and policies;
18. grants/revokes;
19. safe reference seed.

Migration rules:

- migrations are append-only after shared deployment;
- never edit an applied migration; add a corrective migration;
- `cd backend && supabase db reset` must replay the complete chain from empty state;
- review every generated `db diff` before commit;
- never run `supabase db reset --linked` against production;
- do not add Alembic or any second migration history;
- remote dashboard changes must be captured in version-controlled SQL before further schema work;
- do not use SQLAlchemy `create_all()` as the production schema mechanism.

## 11. Seed safety

The demo workflow separates schema/reference data from login-capable Auth users.

- `backend/supabase/seed.sql` contains only safe reference/development data without credentials.
- `backend/scripts/seed_demo.py` creates or finds login-capable users through the backend-only Supabase Auth Admin API, then upserts profiles, memberships and factory data through SQLAlchemy.

The seed command must:

- require `DEMO_SEED_ALLOWED=true`;
- require a target factory code;
- be idempotent by stable codes and normalized emails;
- never delete production data;
- create/invite Auth users only when a backend secret key is explicitly configured;
- never store, hash, print or log an application password in public tables;
- never reset an existing Auth password unless `--reset-password` is explicitly supplied;
- clearly label the factory and generated schedules as demo/simulated;
- run the same candidate-feasibility validation used by the application;
- print only a redacted summary.

## 12. Connection and migration invariants

- `DATABASE_URL` is the backend runtime connection. On Vercel it uses the Supavisor transaction-mode pooler; locally it uses the direct database address printed by `supabase status`.
- Schema deployment is performed by the Supabase CLI, not during an HTTP request or FastAPI startup.
- The backend creates a short-lived SQLAlchemy session per unit of work and closes or rolls it back deterministically.
- Do not hold a database transaction while OR-Tools or SimPy executes.
- Configure psycopg/SQLAlchemy to avoid prepared-statement assumptions incompatible with transaction pooling.
- CI runs `supabase db reset`, then database and RLS integration tests.
- RLS, grants, triggers and functions are versioned in the same SQL migration chain as the tables.
- Provider-owned Auth schema objects are referenced but not recreated.
- Database URLs, credentials, tokens and secret keys never enter snapshots, audit summaries or exports.

## 13. Required database/RLS verification

Automated tests must prove:

1. an anonymous Supabase client cannot read application operational tables;
2. an authenticated browser client cannot read or mutate those tables directly;
3. any permitted self-profile/self-membership policy returns only caller-owned rows;
4. FastAPI denies cross-factory identifiers regardless of trusted DB privileges;
5. the secret key and database URL are absent from frontend bundles/responses;
6. a role change in `factory_members` takes effect on the next protected request;
7. the entire migration chain replays from empty state;
8. SQLAlchemy models and expected database columns/constraints remain in parity;
9. immutable completed schedule rows cannot be casually mutated.
