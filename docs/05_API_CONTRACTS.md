# 05 — FastAPI Contracts and Service Boundaries

## 1. General rules

- FastAPI is the only domain API.
- Application endpoints are under `/api/v1`; liveness/version endpoints may remain at root.
- The frontend calls FastAPI with a Supabase access-token JWT.
- The backend verifies the JWT and loads profile/factory membership from PostgreSQL.
- HTTP JSON uses camelCase; SQLAlchemy/database uses snake_case.
- Every response echoes an `X-Request-ID` UUID.
- Expensive or duplicate-sensitive mutations accept an `Idempotency-Key`.
- Every factory-scoped endpoint validates membership independently of frontend state.
- List endpoints use bounded pagination and deterministic sorting.
- Requests/responses are Pydantic models.
- Route functions handle HTTP concerns; services own business transactions.
- Scheduling/simulation modules are called in-process and never query the database.
- FastAPI OpenAPI is the source for generated frontend types.

## 2. Base URLs

Local:

```text
http://localhost:8000
http://localhost:8000/api/v1
```

Frontend production configuration:

```text
NEXT_PUBLIC_API_BASE_URL=https://<backend-project>.vercel.app/api/v1
```

Do not hard-code production domains.

## 3. Request headers

### Protected JSON request

```text
Authorization: Bearer <Supabase access-token JWT>
Accept: application/json
Content-Type: application/json
X-Request-ID: <uuid, optional>
Idempotency-Key: <opaque value, required for selected POST operations>
```

### CSV upload

```text
Authorization: Bearer <Supabase access-token JWT>
Content-Type: multipart/form-data
X-Request-ID: <uuid>
Idempotency-Key: <required for commit, not preview>
```

Rules:

- never accept user ID/role from a custom authorization header;
- never accept a Supabase secret key as a user credential;
- reject malformed bearer values before route work;
- bound header length;
- create a request ID when missing;
- return the request ID in header and response metadata.

## 4. Standard envelopes

### Success

```json
{
  "data": {},
  "meta": {
    "requestId": "uuid",
    "apiVersion": "1.0"
  }
}
```

### Paginated success

```json
{
  "data": [],
  "meta": {
    "requestId": "uuid",
    "page": 1,
    "pageSize": 25,
    "total": 128,
    "totalPages": 6,
    "sort": "code:asc"
  }
}
```

### Error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request contains invalid fields.",
    "requestId": "uuid",
    "details": {
      "fieldErrors": {
        "dueAt": ["Due time must be after release time."]
      }
    }
  }
}
```

### Status rules

- `200` successful read/update/action;
- `201` created;
- `204` successful deactivate/delete with no body;
- `400` malformed JSON or unsupported query option;
- `401` missing/invalid/expired JWT;
- `403` inactive profile/membership or insufficient role;
- `404` factory-scoped resource not found/hidden;
- `409` uniqueness/version/idempotency/active-run conflict;
- `413` request/file too large;
- `415` unsupported media type;
- `422` field/domain/scheduling precondition failure;
- `429` rate/concurrency limit;
- `500` unexpected failure;
- `503` Supabase Auth/database unavailable;
- `504` controlled optimisation/simulation timeout with no solution.

## 5. Authentication and current-user APIs

Supabase Auth owns login, logout, access/refresh tokens, invitation acceptance and password recovery. FastAPI never accepts ordinary login passwords.

### `GET /api/v1/auth/me`

Returns verified application identity and active memberships.

```json
{
  "data": {
    "user": {
      "id": "uuid",
      "email": "planner@example.com",
      "displayName": "Demo Planner",
      "active": true
    },
    "memberships": [
      {
        "factoryId": "uuid",
        "factoryCode": "DEMO-JOBSHOP",
        "factoryName": "Demo Job Shop",
        "role": "PLANNER",
        "active": true
      }
    ]
  },
  "meta": {"requestId": "uuid", "apiVersion": "1.0"}
}
```

Rules:

- token `sub` is the lookup key;
- missing profile may return `403 ACCESS_PENDING` rather than auto-creating arbitrary membership;
- no token/refresh token is returned;
- update `last_seen_at` in a bounded non-critical path.

### `POST /api/v1/auth/invitations`

Admin only. Uses backend-only Supabase Auth Admin access.

Request:

```json
{
  "factoryId": "uuid",
  "email": "new.user@example.com",
  "displayName": "New User",
  "role": "VIEWER",
  "redirectUrl": "https://approved-frontend.example/auth/callback"
}
```

Behavior:

1. validate role, normalized email and approved redirect allowlist;
2. create pending `membership_invites` row or return idempotent existing invite;
3. call Supabase Auth Admin invite/create API;
4. store Auth UUID when returned;
5. ensure profile/membership on acceptance/verified callback;
6. audit without storing invite token/link.

### `PATCH /api/v1/auth/users/{userId}/access`

Admin only. Activates/deactivates application profile or membership. Password changes remain Supabase Auth responsibility.

## 6. Factory and membership APIs

### `GET /api/v1/factories`

Returns factories where caller has an active membership.

### `POST /api/v1/factories`

Admin bootstrap/authorized admin only. Creates factory and initial membership atomically.

### `GET /api/v1/factories/{factoryId}`

Any active member.

### `PATCH /api/v1/factories/{factoryId}`

Admin only. Uses optimistic version or `If-Match` when implemented.

### `GET /api/v1/factories/{factoryId}/members`

Admin only. Paginated, no Auth credentials.

### `POST /api/v1/factories/{factoryId}/members/invite`

Admin only. Wrapper around the invitation workflow.

### `PATCH /api/v1/factories/{factoryId}/members/{userId}`

Admin only. Changes role/active state. Prevent removing the last active admin unless a replacement is confirmed.

### `DELETE /api/v1/factories/{factoryId}/members/{userId}`

Admin only. Deactivates membership; does not erase historical actor references.

## 7. Master-data APIs

Use consistent resource routes:

```text
/api/v1/factories/{factoryId}/skills
/api/v1/factories/{factoryId}/calendars
/api/v1/factories/{factoryId}/calendar-exceptions
/api/v1/factories/{factoryId}/machines
/api/v1/factories/{factoryId}/workers
/api/v1/factories/{factoryId}/worker-skills
/api/v1/factories/{factoryId}/products
/api/v1/factories/{factoryId}/product-operations
/api/v1/factories/{factoryId}/machine-options
/api/v1/factories/{factoryId}/skill-requirements
/api/v1/factories/{factoryId}/orders
```

### List parameters

```text
page=1
pageSize=25
search=<code/name fragment>
active=true|false|all
sort=code:asc
updatedAfter=<ISO timestamp>
```

Rules:

- page size maximum comes from backend configuration;
- sorting uses an allowlist;
- search length is bounded;
- all queries include `factory_id`;
- IDs from another factory return `404` or `403` according to the security policy.

### Mutations

- `POST` creates;
- `PATCH /{id}` updates mutable fields;
- `DELETE /{id}` deactivates where historical references exist;
- duplicate code returns `409 DUPLICATE_CODE`;
- references to inactive/missing resources return field-level errors;
- product-routing update increments route version;
- released-order routing snapshot is immutable.

### Example machine create

```json
{
  "code": "LATHE-01",
  "name": "Centre Lathe 1",
  "calendarId": "uuid",
  "hourlyCostPaise": 45000,
  "active": true
}
```

### Example worker create

```json
{
  "code": "W-001",
  "displayName": "Worker 1",
  "calendarId": "uuid",
  "regularCapacityMinutes": 420,
  "maxOvertimeMinutes": 120,
  "hourlyCostPaise": 25000,
  "ergonomicExposureLimit": 900,
  "active": true
}
```

### Order release

`POST /api/v1/factories/{factoryId}/orders/{orderId}/release`

Before release, backend validates:

- product/routing active;
- route has ordered operations;
- each operation has at least one active machine option and skill requirement as applicable;
- at least one feasible machine-worker candidate exists under current master data;
- quantity, release/material-ready/due values are valid.

It then creates immutable order-operation snapshots atomically.

## 8. CSV import APIs

### `GET /api/v1/factories/{factoryId}/imports/templates/{type}`

Returns a safe CSV template for a supported type.

### `POST /api/v1/factories/{factoryId}/imports/preview`

Multipart input:

- `type`;
- file;
- mode: `create_only`, `upsert`, or documented supported mode.

Response:

```json
{
  "data": {
    "importToken": "opaque-single-use-token",
    "type": "workers",
    "valid": false,
    "summary": {
      "rows": 20,
      "validRows": 18,
      "errorRows": 2,
      "warningRows": 1
    },
    "errors": [
      {
        "row": 7,
        "column": "calendar_name",
        "code": "REFERENCE_NOT_FOUND",
        "message": "Calendar Day 1 does not exist."
      }
    ],
    "previewRows": []
  },
  "meta": {"requestId": "uuid", "apiVersion": "1.0"}
}
```

Preview must not mutate the database.

### `POST /api/v1/factories/{factoryId}/imports/commit`

Request:

```json
{
  "importToken": "opaque-single-use-token",
  "confirm": true
}
```

Commit rechecks:

- current authorization;
- token ownership/factory/type/expiry;
- file hash and normalized payload;
- current references/uniqueness;
- row limit.

It commits atomically and returns created/updated/skipped counts. Token is invalidated after success or terminal failure.

## 9. Schedule APIs

### `POST /api/v1/factories/{factoryId}/schedules/validate`

Planner/Admin.

Request includes:

- order IDs;
- planning start;
- horizon;
- algorithm;
- objective mode/weights;
- overtime policy;
- solver time/search workers/seed within limits.

Response returns:

- normalized request;
- operation/candidate counts;
- warnings;
- infeasibility diagnostics;
- expected limit usage;
- canonical preview hash.

It does not create a run or call the full optimiser.

### `POST /api/v1/factories/{factoryId}/schedules`

Planner/Admin. Requires `Idempotency-Key`.

Request example:

```json
{
  "name": "Balanced plan — 12 Aug",
  "orderIds": ["uuid"],
  "planningStartUtc": "2026-08-12T03:30:00Z",
  "horizonMinutes": 4320,
  "algorithm": "HUMAN_CENTRIC_OPTIMIZED",
  "objective": {
    "mode": "BALANCED",
    "weights": null
  },
  "allowOvertime": true,
  "solver": {
    "timeLimitSeconds": 20,
    "searchWorkers": 2,
    "seed": 42
  }
}
```

Implementation sequence:

1. authorize;
2. lock/check idempotency and active-run limits;
3. build canonical database-backed snapshot;
4. persist `SOLVING` run and commit;
5. release DB;
6. execute pure scheduler;
7. independently validate result;
8. reopen transaction and recheck run;
9. persist operations/metrics/diagnostics/final status atomically;
10. audit;
11. return run summary.

No partial scheduled operations may remain after a failed persistence transaction.

### `GET /api/v1/factories/{factoryId}/schedules`

Filters:

- status;
- algorithm;
- createdBy;
- createdFrom/createdTo;
- sourceRunId;
- published;
- sort/page.

### `GET /api/v1/factories/{factoryId}/schedules/{runId}`

Returns metadata, objective configuration, provenance, warnings and summary metrics. Large operation arrays are separate.

### `GET /api/v1/factories/{factoryId}/schedules/{runId}/operations`

Paginated/filterable by machine, worker, order, time window and change state.

### `GET /api/v1/factories/{factoryId}/schedules/{runId}/gantt`

Returns a chart-oriented bounded structure grouped by machine/worker plus accessible table fields. This endpoint may be omitted when operations payload already satisfies performance limits.

### `POST /api/v1/factories/{factoryId}/schedules/{runId}/publish`

Planner/Admin. Marks a validated completed run as published without mutating assignments. Requires idempotency.

### `DELETE /api/v1/factories/{factoryId}/schedules/{runId}`

Admin only. Removes a completed run from active schedule views by transitioning it to `ARCHIVED` and clearing publication. Immutable operations, metrics, snapshots and audit evidence are retained. Active `CREATED`, `VALIDATING` or `SOLVING` runs return `409 SCHEDULE_ACTIVE`.

### `POST /api/v1/factories/{factoryId}/schedules/compare`

Request:

```json
{"runIds": ["uuid", "uuid", "uuid"]}
```

Returns aligned metrics, deltas and provenance. Do not infer causality or claim statistical significance.

## 10. Disruption and rescheduling APIs

### `POST /api/v1/factories/{factoryId}/schedules/{runId}/disruptions/preview`

Request contains:

- current time;
- actual operation statuses;
- one or more disruption definitions;
- interruption policy;
- optional freeze window.

Returns:

- completed/in-progress/pending classification;
- affected machines/workers/orders/operations;
- invalid state conflicts;
- operations proposed to freeze/reconsider;
- available repair modes;
- warnings.

Preview does not persist a replacement schedule.

### `POST /api/v1/factories/{factoryId}/schedules/{runId}/reschedule`

Planner/Admin, idempotent.

Request example:

```json
{
  "name": "Breakdown recovery",
  "currentTimeUtc": "2026-08-12T07:30:00Z",
  "executionStates": [],
  "disruptions": [
    {
      "type": "MACHINE_BREAKDOWN",
      "machineId": "uuid",
      "startUtc": "2026-08-12T07:30:00Z",
      "endUtc": "2026-08-12T09:30:00Z"
    }
  ],
  "interruptionPolicy": "RESUME_REMAINING_AFTER_RECOVERY",
  "repairMode": "LOCAL_REPAIR",
  "freezeWindowMinutes": 60,
  "objective": {"mode": "RECOVERY"},
  "solver": {"timeLimitSeconds": 20, "seed": 42}
}
```

Returns/persists a new linked schedule run with:

- schedule-change metrics;
- original/new assignments;
- reason codes;
- delivery/overtime impact;
- affected/unaffected change counts;
- solver provenance.

### `POST /api/v1/factories/{factoryId}/schedules/{runId}/reschedule/compare-strategies`

Runs bounded local/freeze-window/full repair modes from the same immutable snapshot and returns comparable summaries. Apply strict count/time limits.

## 11. Simulation APIs

### `POST /api/v1/factories/{factoryId}/schedules/{runId}/simulations`

Planner/Admin, idempotent.

```json
{
  "scenarioName": "Triangular times with breakdown",
  "processingTimeDistribution": {
    "type": "TRIANGULAR",
    "minimumFactor": 0.85,
    "modeFactor": 1.0,
    "maximumFactor": 1.25
  },
  "replications": 10,
  "baseSeed": 12345,
  "events": [],
  "includeReplicationDetails": true
}
```

Backend enforces interactive replication/scenario limits, releases DB during SimPy execution, persists summary and bounded details, and returns per-replication seeds.

### `GET /api/v1/factories/{factoryId}/simulations/{simulationRunId}`

Returns configuration, provenance, status, aggregate statistics and bounded details.

Large factorial experiments are not exposed as an unrestricted production HTTP endpoint.

## 12. Export and audit APIs

### Schedule export

```text
GET /api/v1/factories/{factoryId}/schedules/{runId}/export?type=operations&format=csv
GET /api/v1/factories/{factoryId}/schedules/{runId}/export?type=metrics&format=csv
GET /api/v1/factories/{factoryId}/schedules/{runId}/export?type=changes&format=csv
GET /api/v1/factories/{factoryId}/schedules/{runId}/export?type=summary&format=html
```

Rules:

- authorize at export time;
- use safe filenames;
- UTF-8 and documented newline behavior;
- neutralize spreadsheet formula prefixes;
- no secrets/hidden personal data;
- include provenance and generated-at timestamp;
- cap rows and response size;
- audit exports without storing file content.

### `GET /api/v1/factories/{factoryId}/audit`

Admin; viewer access only when explicitly approved. Filters by date, actor, action, entity and request ID. Audit summaries remain bounded/redacted.

## 13. Health, readiness and version

### `GET /health`

Liveness only; no full DB query. Response reveals no secrets.

### `GET /ready`

Bounded configuration/database check such as `select 1`. May return `503` with generic dependency status.

### `GET /version`

Returns:

```json
{
  "service": "human-scheduler-backend",
  "version": "0.1.0",
  "apiVersion": "1.0",
  "gitSha": "...",
  "deploymentId": "...",
  "solver": {
    "ortoolsVersion": "...",
    "algorithmVersions": {}
  },
  "databaseMigrationVersion": "..."
}
```

No environment values or connection information.

## 14. Pure scheduling service contracts

Internal functions should resemble:

```python
validate_problem(problem: SchedulingProblem) -> ValidationReport
run_baseline(problem: SchedulingProblem, algorithm: BaselineAlgorithm) -> ScheduleResult
run_optimization(problem: SchedulingProblem) -> ScheduleResult
run_reschedule(problem: ReschedulingProblem) -> ScheduleResult
run_simulation(problem: SimulationProblem) -> SimulationResult
validate_result(problem: SchedulingProblem, result: ScheduleResult) -> ResultValidationReport
```

They:

- have no database/Auth dependency;
- return serializable typed models;
- never mutate input;
- use deterministic ordering/seeds;
- provide structured diagnostics;
- never call HTTP routes.

## 15. Timeouts, retries and concurrency

- Frontend timeout exceeds configured solver time by a small bounded margin and remains within Vercel duration.
- Backend does not automatically retry CP-SAT after a valid time-limit result.
- A transient DB connection may retry once only before a transaction starts.
- Auth JWKS retrieval uses bounded timeout/cache and safe refresh-on-key-miss.
- Safe GETs may retry after token refresh.
- Mutations retry only through idempotency.
- Enforce maximum one active solve per user and bounded active solves per factory.
- Return `429` with retry guidance on concurrency rejection.
- Idempotency records include user, factory, endpoint, key, normalized request hash, result reference/status and expiry.
- Same key plus different payload returns `409 IDEMPOTENCY_KEY_REUSED`.

## 16. Independent result validation

Before persistence, verify:

- every expected operation appears exactly once unless its state permits omission;
- no unknown IDs;
- selected machine/worker is an allowed candidate;
- duration arithmetic;
- operation precedence;
- no machine overlap;
- no worker overlap;
- calendars, breaks, maintenance and disruptions;
- release/material-ready/horizon constraints;
- completed/frozen/in-progress policy;
- recomputed metrics within exact/tolerance rules;
- objective/provenance fields consistent with request/status.

Malformed output must mark the run `FAILED`/`MODEL_INVALID` without persisting partial assignments.

## 17. OpenAPI and compatibility

- Export OpenAPI without requiring a live DB.
- Commit `backend/openapi/openapi.json`.
- Generate frontend types into `frontend/src/lib/api/generated/`.
- CI regenerates and fails on drift.
- Document deprecation before removing a field.
- Prefer additive compatible changes within API v1.
- Breaking changes require a version decision and migration plan.
