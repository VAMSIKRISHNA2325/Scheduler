# 04 — Scheduling, Optimisation and Rescheduling Model

## 1. Solver responsibilities

The pure Python scheduling package inside `backend/app/scheduling/` must provide five independently callable capabilities:

1. domain validation;
2. feasible baseline scheduling;
3. CP-SAT optimisation;
4. dynamic rescheduling;
5. stochastic simulation and metrics.

Each capability has pure domain functions below the HTTP layer. FastAPI must not contain the optimisation logic directly.

## 2. Problem limits

Default interactive limits:

- maximum 50 orders;
- maximum 200 operations;
- maximum 20 machines;
- maximum 50 workers;
- maximum 1,500 feasible machine-worker candidates;
- maximum 10,080 horizon minutes;
- maximum 5 MB JSON request;
- default CP-SAT time limit 20 seconds;
- hard request-configurable CP-SAT limit 50 seconds;
- default search workers 2 on Vercel;
- maximum interactive simulation replications 10.

When a limit is exceeded, return a typed `PROBLEM_LIMIT_EXCEEDED` validation error before model construction.

## 3. Solver request domain model

All identifiers are opaque strings. All times are integer minute offsets from the planning start.

### Metadata

```json
{
  "schemaVersion": "1.0",
  "problemId": "uuid",
  "scheduleRunId": "uuid",
  "planningStartUtc": "2026-08-10T02:30:00Z",
  "timezone": "Asia/Kolkata",
  "horizonMinutes": 4320,
  "currentMinute": 0
}
```

### Machine

```json
{
  "id": "machine-uuid",
  "code": "LATHE-01",
  "hourlyCostPaise": 65000,
  "availability": [
    {"start": 0, "end": 300, "kind": "REGULAR"},
    {"start": 360, "end": 540, "kind": "REGULAR"},
    {"start": 540, "end": 660, "kind": "OVERTIME"}
  ]
}
```

### Worker

```json
{
  "id": "worker-uuid",
  "code": "W-03",
  "skills": {"LATHE": 4, "INSPECTION": 2},
  "hourlyCostPaise": 35000,
  "regularCapacityMinutes": 420,
  "maxOvertimeMinutes": 120,
  "riskExposureLimit": 1260,
  "availability": [
    {"start": 0, "end": 300, "kind": "REGULAR"},
    {"start": 360, "end": 540, "kind": "REGULAR"},
    {"start": 540, "end": 660, "kind": "OVERTIME"}
  ]
}
```

Capacities are totals over the requested horizon, not per-day values, after calendar expansion.

### Order and operation

```json
{
  "id": "order-uuid",
  "code": "ORD-2026-001",
  "quantity": 10,
  "releaseMinute": 0,
  "materialReadyMinute": 0,
  "dueMinute": 900,
  "priority": 4,
  "latePenaltyPaisePerMinute": 500,
  "operations": [
    {
      "id": "order-operation-uuid",
      "sequenceNo": 1,
      "code": "TURN",
      "riskScore": 3,
      "requiredSkills": {"LATHE": 3},
      "machineOptions": [
        {
          "machineId": "lathe-01",
          "setupMinutes": 15,
          "processingMinutes": 70
        },
        {
          "machineId": "lathe-02",
          "setupMinutes": 20,
          "processingMinutes": 60
        }
      ]
    }
  ]
}
```

`processingMinutes` is already quantity-adjusted. Total candidate duration is `setupMinutes + processingMinutes`.

### Objective

```json
{
  "mode": "BALANCED",
  "weights": {
    "weightedTardiness": 30,
    "makespan": 15,
    "setup": 10,
    "overtime": 15,
    "workloadImbalance": 10,
    "riskExposureExcess": 10,
    "scheduleInstability": 10
  },
  "priorityWeights": {"1": 1, "2": 2, "3": 4, "4": 7, "5": 10},
  "stabilityPenalties": {
    "machineChange": 300,
    "workerChange": 200,
    "startShiftPerMinute": 1,
    "unaffectedOperationChange": 500
  }
}
```

Weights are non-negative integers summing to 100. Custom mode must pass the same validation.

### Solver parameters

```json
{
  "timeLimitSeconds": 20,
  "randomSeed": 12345,
  "searchWorkers": 2,
  "logSearchProgress": false,
  "stopAfterFirstFeasible": false
}
```

## 4. Validation pipeline

Validation must happen in this order so errors are useful and the model is never built from unsafe data.

### 4.1 Schema validation

Pydantic validates types, ranges, required fields and enum values.

### 4.2 Identifier validation

- unique machine IDs and codes;
- unique worker IDs and codes;
- unique order IDs and codes;
- unique operation IDs;
- every machine option refers to an existing machine;
- previous assignments refer to known resources.

### 4.3 Time validation

- horizon positive and within limit;
- availability intervals use `[start,end)` and remain within horizon;
- intervals are sorted and non-overlapping after normalization;
- release, material-ready and due minutes are within reasonable bounds;
- due may exceed horizon but must produce a warning;
- candidate durations are positive;
- disruption end is after start.

### 4.4 Routing validation

- every order has at least one operation;
- sequence numbers are unique, positive and continuous for the first-release chain model;
- every operation has at least one active machine option;
- risk score 1–5;
- required skill levels 1–5.

### 4.5 Candidate feasibility validation

For every operation, enumerate candidate pairs `(machine, worker)` where:

- machine is an operation option;
- worker satisfies all skill levels;
- worker certification filtering has already been applied by the web builder;
- total duration fits at least one machine availability interval and at least one worker availability interval, or has a possible common window after resource blocking;
- candidate duration does not exceed horizon.

If an operation has zero pairs, return `NO_FEASIBLE_MACHINE_WORKER_PAIR` with operation ID and missing conditions.

### 4.6 Coarse capacity warnings

Calculate total load by machine type and worker skill. If demand obviously exceeds aggregate available capacity, return a warning. Do not declare infeasible solely from a coarse estimate because alternatives may affect the result.

## 5. Calendar normalization

### 5.1 Availability intervals

Merge touching intervals only when they have the same kind. Keep regular and overtime classifications separate for reporting.

### 5.2 Blocking intervals

For each machine and worker:

1. take the union of all regular and overtime availability;
2. compute its complement within `[0,horizon)`;
3. create fixed blocked intervals for each unavailable gap;
4. add blocked intervals to that resource's `NoOverlap` list.

This prevents operations from crossing breaks, off-shift periods, maintenance and absences.

### 5.3 Overtime modelling

The first-release optimiser uses a workload proxy:

`overtime_proxy[w] = max(0, assigned_duration[w] - regular_capacity[w])`

Post-solve metrics additionally calculate exact overlap of scheduled operations with overtime-classified availability intervals. Store both values in diagnostics when they differ materially.

This limitation must be documented. Do not claim that the objective measures exact paid overtime in every calendar arrangement.

## 6. Baseline heuristic engine

Baselines must be feasible list schedulers, not simple order sorting followed by overlapping assignments.

### 6.1 Common state

Maintain:

- completed operation set;
- ready operation set whose predecessor is complete;
- occupied intervals per machine;
- occupied intervals per worker;
- current worker assigned load;
- order release/material-ready time;
- resource availability intervals.

### 6.2 Earliest common slot function

For a candidate `(operation, machine, worker)`:

1. lower bound is max of order release, material-ready, predecessor end and planning current minute;
2. find the earliest interval of required duration that fits both machine and worker calendars;
3. exclude occupied machine and worker intervals;
4. return start/end or no slot;
5. use half-open interval semantics;
6. avoid minute-by-minute search when possible; advance to the next boundary after a conflict.

This interval utility must be independently unit-tested.

### 6.3 Candidate choice

For the selected ready operation, enumerate candidates and choose the tuple with minimum:

1. end time;
2. start time;
3. setup minutes;
4. current worker load;
5. machine code;
6. worker code.

Stable tie-breaking is required for reproducibility.

### 6.4 Dispatching keys

#### FCFS

Order release, order code, operation sequence.

#### SPT

Minimum feasible candidate duration, due time, order code.

#### EDD

Order due time, priority descending, operation sequence, order code.

#### Critical Ratio

At each selection:

`CR = (due - earliest_possible_start) / max(1, estimated_remaining_processing)`

Choose the lowest ratio first. Use rational comparison or a stable floating-point calculation only in the heuristic; CP-SAT remains integer.

### 6.5 Baseline failure

If no ready operation has a feasible slot within the horizon, return a structured partial result with unscheduled operations and `BASELINE_HORIZON_EXHAUSTED`. Do not call it feasible.

## 7. CP-SAT candidate construction

Let operations be `o`, feasible candidate assignments be `c=(m,w,d,setup,processing)`.

For each operation:

- create master integer `start[o]` in `[0,horizon]`;
- create master integer `end[o]` in `[0,horizon]`;
- for each candidate create Boolean `present[o,c]`;
- create optional interval `interval[o,c] = OptionalInterval(start[o], duration[c], end[o], present[o,c])`;
- enforce `sum_c present[o,c] == 1`.

Using one master start and end is valid because exactly one fixed-duration candidate is present.

Create aggregated assignment Booleans when needed:

- `assigned_machine[o,m] = sum(present[o,c] for candidates using m)`;
- `assigned_worker[o,w] = sum(present[o,c] for candidates using w)`.

Because exactly one candidate is selected, these expressions are 0 or 1. Add explicit BoolVars only when required for reified constraints or response extraction.

## 8. Hard constraints

### 8.1 Precedence

For consecutive operations in an order:

`start[next] >= end[current]`

### 8.2 Release and material readiness

For the first operation:

`start[first] >= max(releaseMinute, materialReadyMinute, currentMinute)`

The precedence chain carries this restriction forward.

### 8.3 Machine capacity

For each machine, add all optional operation intervals assigned to that machine plus fixed blocked intervals to `AddNoOverlap`.

### 8.4 Worker capacity

For each worker, add all optional operation intervals assigned to that worker plus fixed blocked intervals to `AddNoOverlap`.

### 8.5 Skill compatibility

Enforced by candidate generation. Never create a candidate for an unqualified worker.

### 8.6 Horizon

`end[o] <= horizon`

### 8.7 Frozen completed operations

Completed operations are not decision variables in the future solve. They remain in the returned schedule as fixed historical records and may be represented as fixed intervals only when needed to block a resource interval overlapping the future horizon.

### 8.8 Frozen pending or in-progress operations

For a frozen operation:

- force the matching candidate presence to 1;
- force all other candidates to 0;
- set start and end to fixed values;
- verify the fixed assignment remains compatible with updated disruption calendars;
- if it conflicts, apply the documented interruption policy rather than silently unfreezing it.

### 8.9 In-progress interruption policies

#### Unaffected

Keep original assignment and remaining planned interval fixed.

#### Resume remaining after recovery

Create a replacement remaining-work operation with:

- same machine unless explicitly allowed otherwise;
- same or qualified worker according to policy;
- release equal to recovery end;
- duration equal to recorded remaining minutes;
- link to original operation ID and mark as resumed.

#### Restart full operation after recovery

Create a replacement operation with full candidate duration and release at recovery end. The original interrupted execution is stored as history but not credited as completed output.

The UI must require a choice for a breakdown that intersects an in-progress operation.

## 9. Completion, tardiness and makespan variables

For each order:

- completion is end of its last operation;
- `tardiness[o] >= completion[o] - due[o]`;
- `tardiness[o] >= 0`.

Weighted tardiness score:

`sum(tardiness[o] × priority_weight[priority[o]])`

Cost tardiness:

`sum(tardiness[o] × late_penalty_paise_per_minute[o])`

Create makespan as the maximum end of all future scheduled operations. For a reschedule, report both total planning-horizon makespan and future makespan from current minute.

## 10. Setup metric

First release uses fixed setup minutes attached to the selected machine option:

`total_setup = sum(present[o,c] × setup[c])`

Setup is included in the optional interval duration. Processing minutes are stored separately for reporting.

Sequence-dependent family setup is explicitly deferred. Do not implement a misleading pairwise objective that counts all ordered pairs as setups.

## 11. Worker load and overtime

For each worker:

`load[w] = sum(present[o,c] × duration[c] for c using w)`

`overtime_proxy[w] = max(0, load[w] - regular_capacity[w])`

Enforce a hard upper limit:

`load[w] <= regular_capacity[w] + max_overtime[w]`

This limit is over the horizon. The web builder expands per-day capacities to the horizon.

## 12. Workload balance

Worker capacities may differ, so use utilisation basis points.

For each active worker:

`util_num[w] = load[w] × 10000`

Use CP-SAT integer division by constant capacity:

`util_bp[w] = floor(util_num[w] / max(1,total_available_capacity[w]))`

Create `max_util_bp` and `min_util_bp`, then:

`workload_range_bp = max_util_bp - min_util_bp`

Exclude inactive workers and workers with zero availability. Report coefficient of variation after solve; do not optimise CV directly in the first release.

## 13. Ergonomic exposure

For each worker:

`exposure[w] = sum(present[o,c] × duration[c] × risk_score[o])`

`excess[w] = max(0, exposure[w] - risk_exposure_limit[w])`

Objective component:

`risk_exposure_excess = sum(excess[w])`

Optionally enforce a hard absolute ceiling configured above the soft limit. The default first release keeps the documented limit soft but prevents nonsensical exposure through worker capacity and optional ceiling.

## 14. Schedule stability

For rescheduling, every pending operation with a previous assignment receives comparison variables.

### Machine change

`machine_change[o] = 1 - assigned_machine[o, previous_machine]`

If the previous machine is no longer a valid candidate, fix change to 1 and add reason `PREVIOUS_MACHINE_UNAVAILABLE`.

### Worker change

`worker_change[o] = 1 - assigned_worker[o, previous_worker]`

### Start deviation

Create integer `start_delta[o] = start[o] - previous_start[o]` and `abs_start_delta[o]` using `AddAbsEquality`.

Optionally cap the objective contribution at a configured threshold while still reporting full deviation. If capped, use a separate variable and document it.

### Unaffected-operation change

The affected-set classifier marks operations. A change to an operation outside the affected set receives an additional penalty.

### Stability score

```text
sum(machine_change × machine_penalty)
+ sum(worker_change × worker_penalty)
+ sum(abs_start_delta × per_minute_penalty)
+ sum(unaffected_changed × unaffected_penalty)
```

## 15. Objective modes

Default weights, summing to 100:

| Component | Delivery | Worker | Cost | Balanced | Recovery |
|---|---:|---:|---:|---:|---:|
| Weighted tardiness | 45 | 20 | 25 | 30 | 25 |
| Makespan | 25 | 10 | 10 | 15 | 10 |
| Setup | 10 | 5 | 20 | 10 | 5 |
| Overtime | 5 | 25 | 20 | 15 | 10 |
| Workload imbalance | 5 | 20 | 5 | 10 | 5 |
| Risk exposure excess | 5 | 15 | 5 | 10 | 5 |
| Schedule instability | 5 | 5 | 15 | 10 | 40 |

For an initial schedule with no previous schedule, schedule instability is fixed to zero and its weight is ignored after normalization.

## 16. Objective scaling

Raw components have different units. Use fixed integer coefficients calculated from documented scales.

### 16.1 Scales

Prefer a feasible baseline generated on the same snapshot:

- tardiness scale: max(1, baseline weighted tardiness);
- makespan scale: max(1, baseline makespan);
- setup scale: max(1, baseline setup);
- overtime scale: max(1, total allowed overtime);
- workload scale: 10000 basis points;
- exposure scale: max(1, sum worker exposure limits);
- stability scale: max(1, operation count × 1000).

When a baseline value is zero, use the theoretical fallback above rather than dividing by zero.

### 16.2 Coefficients

Use a common precision, for example 1,000,000:

`coefficient_i = max(1, round(weight_i × precision / scale_i))` for positive weights.

Objective:

`Minimize sum(coefficient_i × component_i)`

Return raw values, scales, weights and coefficients so the result is explainable.

### 16.3 Overflow safety

Estimate upper bounds before model creation. Keep products within signed 64-bit CP-SAT limits. Reduce common precision when necessary and return a warning. Unit-test maximum configured sizes.

## 17. CP-SAT parameters

Default interactive settings:

- `max_time_in_seconds = request time limit`;
- `num_search_workers = request value bounded by environment`;
- `random_seed = request seed`;
- `log_search_progress = false` in production;
- `relative_gap_limit` optional, default unset;
- do not use undocumented parameters without a decision record.

For reproducible research comparisons:

- use `num_search_workers = 1`;
- fixed seed;
- fixed OR-Tools version;
- fixed time limit;
- repeat when evaluating stochastic search variation.

## 18. Solver statuses

Map CP-SAT accurately:

- `OPTIMAL` → persisted optimal;
- `FEASIBLE` → feasible within limit, not proven optimal;
- `INFEASIBLE` → proven infeasible;
- `MODEL_INVALID` → model construction defect or invalid request;
- `UNKNOWN` with no solution → `TIME_LIMIT_NO_SOLUTION` or `UNKNOWN` diagnostic;
- unexpected exception → `FAILED`.

Never label a time-limited feasible solution optimal.

## 19. Post-solve validation

Before returning a feasible result, independently verify:

1. every requested operation appears exactly once;
2. selected machine is an allowed option;
3. selected worker satisfies all required skills;
4. `end = start + setup + processing`;
5. operation lies within horizon;
6. operation lies entirely inside machine and worker availability union;
7. no machine overlap;
8. no worker overlap;
9. precedence;
10. releases and material readiness;
11. frozen assignment and time constraints;
12. worker load and overtime hard limits;
13. metrics recompute consistently.

If validation fails, return `INTERNAL_SOLUTION_VALIDATION_FAILED`, log the run ID and do not return the invalid operations as an accepted schedule.

## 20. Infeasibility diagnostics

### Required pre-model diagnostics

- operation has no machine option;
- operation has no qualified worker;
- no common availability window long enough;
- frozen operation conflicts with disruption;
- release/material time leaves no horizon;
- worker or machine unknown;
- invalid calendar.

### Solver-proven infeasibility

Return:

- solver status;
- precheck warnings;
- likely bottleneck resources based on load/capacity ratio;
- list of frozen constraints;
- suggestion codes, not automatic changes.

### Optional explicit relaxed diagnostic mode

Only when caller sets `diagnosticRelaxation=true`, run staged models and report which relaxation restores feasibility:

1. allow extra overtime;
2. extend horizon;
3. unfreeze pending freeze-window operations;
4. allow all future operations to move.

Do not persist a relaxed schedule as a normal feasible schedule unless the user explicitly accepts the changed assumptions in a new run.

## 21. Disruption model

### Machine breakdown

Required fields:

- machine ID;
- start minute;
- end minute;
- interruption policy if it intersects in-progress work.

Overlay the interval as blocked machine time.

### Worker absence

Required fields:

- worker ID;
- start minute;
- end minute.

Overlay as blocked worker time.

### Material delay

Required fields:

- order ID;
- new material-ready minute.

Update the order release lower bound. Reject a new value earlier than the existing material-ready time unless the user is explicitly correcting data.

### Urgent order

The problem snapshot includes a new released order with its routing and current-minute release. Priority and due date are visible. It must pass normal candidate validation.

### Rework

After required disruptions are complete, support creating a new operation linked to an existing order operation. It has an explicit route position, duration/options and release minute. Do not mutate a completed historical operation.

## 22. Affected-set classification

For local repair:

1. direct set includes operations whose prior machine/worker interval intersects a disruption;
2. direct set includes operations in a materially delayed order;
3. direct set includes all operations of an urgent order;
4. direct set includes inserted rework;
5. add every downstream operation of a directly affected operation in the same order;
6. optionally add operations sharing the disrupted resource within a configurable time buffer;
7. label every operation as `COMPLETED`, `IN_PROGRESS`, `AFFECTED_PENDING` or `UNAFFECTED_PENDING`.

Persist the classifier output in problem diagnostics.

## 23. Repair policies

### Local repair

- freeze completed operations;
- handle in-progress operations by policy;
- freeze unaffected pending operations at prior machine, worker, start and end;
- optimise affected pending operations;
- if infeasible, return `LOCAL_REPAIR_INFEASIBLE`; do not silently expand scope.

### Freeze-window repair

- freeze completed and in-progress operations;
- freeze pending operations starting before `currentMinute + freezeWindowMinutes`;
- allow all later pending operations to move with stability penalties.

### Full future reschedule

- freeze completed and in-progress operations;
- allow every future pending operation to move;
- still calculate stability metrics against the source schedule.

### Local versus full recommendation

When both are run, the web application compares:

- feasibility;
- weighted objective under the same mode;
- tardiness;
- overtime;
- number of changes;
- unaffected changes;
- solve time.

The recommendation is a transparent rule, for example:

- prefer local if feasible and its normalized score is within a configured tolerance of full reschedule;
- prefer full if local is infeasible or exceeds the tolerance;
- show both results and the tolerance.

Do not hide the non-recommended alternative.

## 24. Deterministic explanations

Explanation generation compares source and result plus disruptions. It does not use an LLM.

Required reason codes:

- `MACHINE_BREAKDOWN_AVOIDANCE`
- `WORKER_ABSENCE_AVOIDANCE`
- `MATERIAL_NOT_READY`
- `URGENT_ORDER_INSERTED`
- `DOWNSTREAM_PRECEDENCE_SHIFT`
- `ALTERNATIVE_MACHINE_SELECTED`
- `QUALIFIED_WORKER_SELECTED`
- `DUE_DATE_PROTECTION`
- `OVERTIME_REDUCTION`
- `WORKLOAD_BALANCE`
- `RISK_EXPOSURE_REDUCTION`
- `STABILITY_PRESERVED`
- `FREEZE_WINDOW`
- `FULL_RESCHEDULE_TRADEOFF`
- `REWORK_INSERTED`

Example explanation:

> OP-17 moved from LATHE-01 to LATHE-02 because LATHE-01 is unavailable from 11:30 to 13:30. W-06 was selected because the worker meets the LATHE level-3 requirement and had available capacity. The start moved by 45 minutes; the order remains on time.

Explanations must state facts supported by the schedule comparison. Do not claim causal optimality that the solver cannot prove.

## 25. Metrics implementation

Metrics are pure functions accepting problem and result.

Required metric modules:

- order completion/tardiness;
- makespan;
- resource busy time and availability;
- exact overtime interval overlap;
- setup and processing totals;
- worker load and utilization;
- exposure;
- stability;
- cost;
- solver metadata.

Calculate metrics in Python and independently recalculate critical invariants in TypeScript before persistence.

## 26. Cost model

### Regular labour cost

For each worker, regular scheduled minutes × hourly rate / 60.

### Overtime cost

Exact scheduled overtime minutes × hourly rate × overtime multiplier / 60.

### Machine cost

Busy setup and processing minutes × machine hourly rate / 60.

### Delay cost

Order tardiness × order late penalty per minute.

### Total modelled cost

Sum of the above. Use integer paise and a documented rounding policy. Report costs as estimates.

## 27. Required solver tests

### Small analytical fixtures

1. one order, one operation, one machine, one worker;
2. two operations with precedence;
3. two orders competing for one machine;
4. alternative machines with different durations;
5. unqualified worker excluded;
6. worker and machine break interval;
7. due-date tardiness;
8. worker overtime hard limit;
9. balanced load fixture;
10. risk exposure penalty fixture;
11. frozen operation fixture;
12. machine breakdown local repair;
13. worker absence full reschedule;
14. material delay;
15. urgent order;
16. infeasible no-candidate case;
17. time-limit status mapping;
18. post-solve validator catches an intentionally corrupted result.

### Property checks

For generated small valid problems:

- all accepted schedules satisfy precedence and no-overlap;
- changing display codes does not change numeric feasibility;
- same seed and single search worker yields the same result for the same version;
- metric calculations are non-negative and internally consistent;
- adding an unavailable interval cannot create an earlier feasible slot for the affected resource.

## 28. Advanced features gated after completion

Only begin these after all required acceptance tests pass:

- sequence-dependent setup using a circuit model;
- multiple workers per operation;
- multi-factory combined planning;
- online rescheduling from live IoT events;
- robust optimisation across processing-time scenarios;
- Pareto frontier generation;
- learning processing times from historical execution.
