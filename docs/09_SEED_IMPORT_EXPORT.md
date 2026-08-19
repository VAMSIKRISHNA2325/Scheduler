# 09 — Demonstration Dataset, Import Templates and Export Rules

## 1. Demonstration factory

Create one deterministic demo factory:

- code: `DEMO-JOBSHOP`;
- name: `Human-Centric Scheduling Demonstration Plant`;
- timezone: `Asia/Kolkata`;
- currency: `INR`;
- planning horizon default: 3 days / 4,320 minutes;
- day shift: 08:00–13:00 and 14:00–17:00 regular;
- overtime: 17:00–19:00;
- Sunday unavailable.

Every screen must show a `Demo data` badge for this factory.

## 2. Skills

Create:

| Code | Name |
|---|---|
| `CUTTING` | Cutting operation |
| `LATHE` | Lathe operation |
| `MILLING` | Milling operation |
| `DRILLING` | Drilling operation |
| `INSPECTION` | Quality inspection |
| `MATERIAL` | Material handling |

## 3. Machines

Create six machines:

| Code | Name | Type | Hourly cost INR | Calendar |
|---|---|---|---:|---|
| `CUT-01` | Band Saw 1 | Cutting | 450 | standard |
| `LATHE-01` | CNC Lathe 1 | Lathe | 750 | standard |
| `LATHE-02` | Conventional Lathe 2 | Lathe | 600 | standard |
| `MILL-01` | Milling Centre 1 | Milling | 900 | standard |
| `DRILL-01` | Drill Press 1 | Drilling | 400 | standard |
| `QC-01` | Inspection Station 1 | Inspection | 300 | standard |

Add one planned maintenance exception on `MILL-01` during the second day for a seeded scenario.

## 4. Workers

Create ten anonymised workers with varied skills and costs. Codex should define a stable table in the seed script, for example:

| Code | Name | Main skills | Regular min/day | Max OT/day | Risk limit/day |
|---|---|---|---:|---:|---:|
| `W-01` | Worker 01 | Cutting 4, Material 3 | 420 | 120 | 1260 |
| `W-02` | Worker 02 | Lathe 5, Inspection 2 | 420 | 120 | 1260 |
| `W-03` | Worker 03 | Lathe 4, Drilling 3 | 420 | 120 | 1260 |
| `W-04` | Worker 04 | Milling 5 | 420 | 90 | 1200 |
| `W-05` | Worker 05 | Drilling 4, Cutting 2 | 420 | 120 | 1260 |
| `W-06` | Worker 06 | Lathe 3, Milling 3 | 420 | 120 | 1260 |
| `W-07` | Worker 07 | Inspection 5 | 420 | 60 | 1050 |
| `W-08` | Worker 08 | Material 4, Inspection 2 | 420 | 120 | 1260 |
| `W-09` | Worker 09 | Drilling 3, Material 2 | 420 | 120 | 1260 |
| `W-10` | Worker 10 | Inspection 3, Material 3 | 420 | 90 | 1150 |

Skill combinations must ensure every seeded operation has at least one candidate and several operations have alternatives.

## 5. Products and routings

Create five products with 3–6 operations each.

### `P-100` — Stepped Shaft

1. CUT — risk 2 — `CUT-01` — setup 10, run 4/unit — Cutting level 2
2. TURN — risk 3 — `LATHE-01` or `LATHE-02` — different setup/run times — Lathe level 3
3. DRILL — risk 3 — `DRILL-01` — Drilling level 2
4. INSPECT — risk 1 — `QC-01` — Inspection level 2

### `P-200` — Flanged Bush

1. CUT
2. TURN
3. MILL
4. DRILL
5. INSPECT

### `P-300` — Mounting Plate

1. CUT
2. MILL
3. DRILL
4. INSPECT

### `P-400` — Coupling Hub

1. CUT
2. TURN
3. MILL
4. DRILL
5. INSPECT

### `P-500` — Precision Pin

1. CUT
2. TURN
3. MILL
4. INSPECT

Codex must ensure the final seed is internally consistent and uses the six documented machines. All documentation, seed output and screenshots must agree.

## 6. Orders

Generate 30 released orders using a deterministic seed.

Rules:

- order codes `ORD-001` to `ORD-030`;
- product mix covers all products;
- quantities 5–25;
- release times across first shift and first two days;
- material-ready time at or after release;
- due-date tightness mix: 30% tight, 50% medium, 20% loose;
- priorities 1–5 with few priority-5 orders;
- delay penalty increases with priority;
- at least one order due near a machine bottleneck;
- no seeded order is impossible under the full horizon;
- seed stores formula/version so regeneration is reproducible.

Create optional seeded scenario sets rather than hard-coded result schedules:

- normal load;
- machine-breakdown scenario;
- worker-absence scenario;
- material-delay scenario;
- urgent-order scenario.

## 7. Demo Auth identities and application memberships

Create one admin and optionally planner/viewer identities only when demo bootstrap is explicitly enabled. Supabase Auth owns credentials; the application database stores only `profiles` and `factory_members`.

Required/optional environment:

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
SUPABASE_SECRET_KEY=             # backend-only Auth Admin access
```

The trusted bootstrap/seed script:

1. refuses to run unless `DEMO_SEED_ALLOWED=true`;
2. normalizes and validates each configured email;
3. validates password policy without logging the password;
4. uses Supabase Auth Admin to find or create the Auth identity;
5. never stores a password hash in an application table;
6. creates or updates the corresponding `profiles` row and factory membership;
7. is idempotent by normalized email and stable factory code;
8. does not reset an existing Auth password unless an explicit `--reset-password` flag is supplied;
9. never prints a password, access token, refresh token, invite link, secret key or full DB URL;
10. supports `--dry-run` and prints a redacted summary;
11. refuses a production-like target unless an additional explicit confirmation flag is supplied;
12. audits production invitation/bootstrap actions when executed through the API.

Use anonymized names such as `Demo Admin`, `Demo Planner` and `Demo Viewer`. Public self-sign-up is not required.

## 8. CSV templates

CSV comments are not possible in standard CSV, so each downloaded template includes a header row plus one filled example row that the user replaces with their own data before importing. On machines and workers, `calendar_name` is matched against an existing calendar's name (case-insensitive); calendars have no separate code.

### `machines.csv`

```text
machine_code,name,machine_type,calendar_name,hourly_cost_inr,default_setup_minutes,active,notes
```

### `skills.csv`

```text
skill_code,name,description,active
```

### `workers.csv`

```text
worker_code,display_name,calendar_name,regular_capacity_minutes_per_day,max_overtime_minutes_per_day,hourly_cost_inr,risk_exposure_limit_per_day,active,notes
```

### `worker_skills.csv`

```text
worker_code,skill_code,level,certified_until
```

### `calendars.csv`

For simple imports:

```text
calendar_code,name,timezone,day_of_week,start_time,end_time,kind
```

Multiple rows may define one calendar. Exceptions use a separate template.

### `calendar_exceptions.csv`

```text
calendar_code,action,start_at,end_at,reason_code,note
```

### `products.csv`

```text
product_code,name,family_code,active
```

### `product_operations.csv`

```text
product_code,sequence_no,operation_code,operation_name,ergonomic_risk_score,notes
```

### `operation_machine_options.csv`

```text
product_code,operation_code,machine_code,setup_minutes,run_minutes_per_unit,active
```

### `operation_skill_requirements.csv`

```text
product_code,operation_code,skill_code,minimum_level
```

### `orders.csv`

```text
order_code,product_code,quantity,release_at,material_ready_at,due_at,priority,late_penalty_inr_per_minute,status,notes
```

Dates must use documented ISO 8601 format with timezone or be interpreted in factory timezone with a visible warning.

## 9. Import validation rules

### File-level

- CSV only in first release;
- maximum 5 MB;
- UTF-8 or UTF-8 BOM;
- required headers exactly once;
- reject duplicate headers;
- configurable delimiter is not required initially;
- maximum row count per import, for example 5,000;
- no embedded binary content.

### Cell-level

- trim surrounding whitespace;
- normalize codes to uppercase;
- normalize email lowercase;
- reject control characters;
- enforce field lengths;
- parse booleans from a small documented set;
- parse dates strictly;
- parse money using decimal input and convert to paise without binary floating-point error;
- reject negative durations/costs;
- risk/skill/priority in range.

### Relational

- referenced codes exist or appear earlier in an allowed multi-file workflow;
- no duplicate unique code in the file;
- no duplicate database conflict in create-only mode;
- product operations have unique sequences;
- machine options refer to operation and machine;
- worker skills refer to active worker/skill;
- order due after release;
- released order has valid product routing.

### Error output

Each error contains:

- source row number, counting header as row 1;
- column;
- machine-readable code;
- readable message;
- invalid value redacted when sensitive;
- suggested correction where deterministic.

## 10. Import transaction behaviour

- validation does not mutate database;
- commit revalidates;
- commit occurs in one transaction per import;
- any blocking error rolls back all rows;
- return created, updated, unchanged and skipped counts;
- audit import type, file hash and counts, not full file content;
- product routing imports create one coherent new version.

## 11. Export schemas

### Operations export

```text
schedule_name,status,order_code,product_code,operation_sequence,operation_code,machine_code,worker_code,planned_start,planned_end,setup_minutes,processing_minutes,risk_score,frozen,machine_changed,worker_changed,start_shift_minutes,reason_codes
```

### Machine export

Grouped/sorted by machine and start, using the same columns plus machine utilisation summary.

### Worker export

Grouped/sorted by worker and start, with regular/overtime classification and exposure contribution.

### Metrics export

```text
metric_code,metric_name,value,unit,description
```

### Comparison export

```text
metric_code,reference_run,comparison_run,reference_value,comparison_value,absolute_difference,percentage_difference,unit
```

### Changes export

```text
order_code,operation_code,previous_machine,new_machine,previous_worker,new_worker,previous_start,new_start,start_shift_minutes,reason_codes,explanation
```

## 12. CSV safety

Before writing a text cell, if the first non-whitespace character is `=`, `+`, `-` or `@`, prefix a single quote. Quote cells correctly, use CRLF and UTF-8 BOM. Tests must cover commas, quotes, newlines and formula prefixes.

## 13. Print summary

Provide a print-specific route or stylesheet containing:

- project/factory name;
- schedule metadata;
- objective mode;
- KPI table;
- compact machine schedule;
- warnings;
- provenance;
- “simulated/academic prototype” disclaimer when relevant.

Do not rely on screenshot-only chart printing.
