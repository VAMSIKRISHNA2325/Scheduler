# 01 — Product Specification

## 1. Product statement

The system is a decision-support application for small and medium manufacturing job shops. It creates production schedules that jointly assign operations to compatible machines and qualified workers. It also repairs schedules after disruptions while balancing delivery performance with worker-centred objectives.

The application is not an ERP replacement and does not control machines. It is a planning, comparison, simulation and research prototype suitable for a B.Tech Industrial and Production Engineering major project.

## 2. Research question

Can a human-centric dynamic scheduling model maintain acceptable delivery performance while reducing overtime, workload imbalance, ergonomic exposure and unnecessary reassignment under stochastic shop-floor disruptions?

A second comparison question is:

When does local schedule repair become inferior to complete future rescheduling?

## 3. Required users and permissions

### Administrator

- creates and edits factory settings;
- manages application users and roles;
- manages all master data;
- can seed or reset demo data only in non-production or explicitly enabled demo environments;
- can view audit history;
- can run, publish and archive schedules.

### Production planner

- manages machines, workers, products, routes, calendars and orders;
- imports data;
- runs baselines and optimisers;
- publishes a schedule;
- records disruptions;
- runs rescheduling and simulation;
- exports results.

### Viewer

- views dashboards, schedules, comparisons and reports;
- cannot mutate master data or run/publish a schedule.

All authorization must be checked on the server. Hiding a button is not authorization.

## 4. Required end-to-end demonstration

A complete demonstration must be possible from a fresh seeded database:

1. Sign in as a planner.
2. Select the seeded demonstration factory.
3. Review six machines, ten workers, worker skills, calendars and five product routings.
4. Review or import thirty production orders.
5. Create an FCFS schedule and view its KPIs.
6. Create EDD and machine-focused schedules.
7. Create a balanced human-centric schedule.
8. Compare tardiness, makespan, setup, utilisation, overtime, workload variation and ergonomic exposure.
9. Open machine and worker Gantt charts.
10. Introduce a two-hour breakdown on a selected machine at a chosen current time.
11. Preview the affected operations.
12. Run local repair and full future rescheduling.
13. Compare schedule changes and delivery impact.
14. Open deterministic explanations for changed operations.
15. Run a small stochastic simulation with a chosen seed and five replications.
16. Export schedule operations, KPI comparison and disruption changes as CSV.

No database console or code editing may be needed during this demonstration.

## 5. Core functional requirements

### FR-001 Factory configuration

The user can create a factory with name, code, timezone, currency, planning horizon defaults and cost parameters. The first release supports one active factory at a time in the UI, while the database remains factory-scoped.

### FR-002 Machine management

The user can manage machine code, name, type, active state, hourly operating cost, default calendar and optional notes. Machine codes are unique within a factory.

### FR-003 Worker and skill management

The user can manage anonymised worker codes, display names, shift calendars, regular capacity, maximum overtime, cost, ergonomic-exposure threshold and skill levels. Worker codes are unique within a factory.

### FR-004 Calendar management

The user can create recurring weekly availability segments and dated exceptions. Segments are classified as `REGULAR` or `OVERTIME`. Gaps are unavailable. Exceptions can add availability or block an interval for maintenance, leave, absence or a break.

### FR-005 Product routing

A product contains an ordered sequence of operations. Each operation contains:

- sequence number;
- operation code and name;
- ergonomic-risk score from 1 to 5;
- one or more machine options;
- setup minutes for each machine option;
- run minutes per unit for each machine option;
- one or more required skills with minimum levels.

The first release assigns one machine and one worker to each operation.

### FR-006 Order management

An order contains:

- order code;
- product;
- quantity;
- release date/time;
- material-ready date/time;
- due date/time;
- priority from 1 to 5;
- delay penalty per minute;
- status and notes.

Creating or releasing an order instantiates an immutable routing snapshot for scheduling reproducibility.

### FR-007 CSV import

The application provides downloadable templates, preview validation, row-level errors and atomic commit for master data and orders. Invalid rows do not partially update the database.

### FR-008 Baseline schedules

The solver provides:

- FCFS;
- SPT;
- EDD;
- Critical Ratio.

Baselines must enforce the same hard feasibility constraints as the optimiser so comparisons are fair.

### FR-009 Machine-focused optimisation

The system provides a CP-SAT mode that prioritises makespan, weighted tardiness and fixed setup time while setting human-centred weights to zero or minimal reporting-only values.

### FR-010 Human-centric optimisation

The system provides modes:

- delivery-focused;
- worker-focused;
- cost-focused;
- balanced;
- recovery/stability-focused;
- custom weights.

Hard constraints remain unchanged across modes. Only objective weights change.

### FR-011 Schedule result

Every schedule result includes:

- solver status;
- objective value and components;
- solve time;
- best bound and relative gap when available;
- machine and worker assignments;
- planned start and end;
- setup and processing minutes;
- order completion and tardiness;
- resource utilisation;
- overtime and workload metrics;
- risk exposure;
- warnings;
- input hash, input snapshot, seed and solver version.

### FR-012 Publication

A completed schedule run is immutable. A planner can mark one run as the currently published plan. Publication creates an audit entry; it does not overwrite prior runs.

### FR-013 Disruption recording

Required disruption types are:

- machine breakdown;
- worker absence;
- material delay;
- urgent-order arrival.

Optional after the required types pass all tests:

- planned maintenance;
- rework insertion.

### FR-014 Affected-operation preview

Before rescheduling, the application shows directly affected and downstream operations, frozen operations, movable operations and the selected interruption policy.

### FR-015 Rescheduling

The user can run:

- local repair;
- freeze-window repair;
- full future rescheduling.

Completed operations are frozen. In-progress operations follow the explicit policy. Pending assignments can be penalised for machine changes, worker changes and start-time movement.

### FR-016 Explanation

For every changed operation, the system returns one or more deterministic reason codes and readable explanations. Examples include resource unavailability, downstream precedence, skill-compatible alternative, due-date protection, overtime reduction and stability preservation.

### FR-017 Simulation

The user can execute a bounded simulation using processing-time variability, fixed disruptions, rework probability and explicit random seed. Interactive runs are deliberately small.

### FR-018 Method comparison

The application compares methods on the same problem snapshot. It must not compare schedules generated from different order sets, calendars or cost assumptions without a visible warning.

### FR-019 Cost calculation

The application estimates regular labour cost, overtime cost, machine cost, setup cost and delay penalty using explicit user-configurable assumptions. The estimate must be labelled as modelled cost, not audited accounting cost.

### FR-020 Export

Required exports:

- scheduled operations CSV;
- machine schedule CSV;
- worker schedule CSV;
- KPI comparison CSV;
- disruption change log CSV;
- print-friendly schedule summary.

## 6. Non-functional requirements

### NFR-001 Correctness

A schedule accepted as feasible must satisfy all hard constraints. A post-solve validator must independently check the result before persistence.

### NFR-002 Reproducibility

Every run stores the complete problem snapshot, input hash, algorithm, objective settings, random seed, solver version and application version.

### NFR-003 Performance

Target interactive instance:

- up to 200 operations;
- validation under 2 seconds in ordinary conditions;
- baseline generation under 5 seconds;
- CP-SAT search time limit of 20 seconds by default;
- total synchronous solver API response target under 30 seconds;
- result page usable with at least 200 Gantt bars.

Targets are measured and reported; they are not silently guaranteed.

### NFR-004 Reliability

A failed or timed-out solve must not corrupt a prior schedule or leave partial operations. Status and error details must remain inspectable.

### NFR-005 Security

- authenticated access;
- role-based permissions;
- factory-scoped data;
- no solver secret in browser bundles;
- no password or token logging;
- size and rate safeguards;
- validated imports and API payloads;
- safe CSV output.

### NFR-006 Privacy and human factors

Use anonymised worker codes in demonstration and research output. Do not claim to medically measure fatigue. Ergonomic risk is a transparent planning score based on entered assessment values.

### NFR-007 Accessibility

The application must support keyboard navigation, labelled controls, focus states, readable error messages, adequate contrast and table alternatives for charts.

### NFR-008 Maintainability

The frontend, FastAPI backend, pure scheduling/simulation modules, Supabase database infrastructure and research scripts have separated responsibilities, automated tests and documented commands.

## 7. KPI definitions

All KPI calculations use integer minutes internally.

### Makespan

`max(operation end) - planning start`

### Order completion

End time of the last operation of the order.

### Tardiness

`max(0, order completion - due time)`

### Weighted tardiness

`tardiness × priority weight` or `tardiness × configured delay penalty`; both values may be reported, but the selected objective definition must be explicit.

### On-time rate

`orders with zero tardiness / completed scheduled orders`

### Machine utilisation

`busy setup and processing minutes / available machine minutes in horizon`

### Worker utilisation

`assigned setup and processing minutes / available worker minutes in horizon`

### Scheduled overtime

Minutes of a worker operation intersecting calendar segments classified as overtime.

### Workload imbalance

Report at least:

- utilisation range: maximum minus minimum active-worker utilisation;
- coefficient of variation, when mean utilisation is non-zero.

### Ergonomic exposure

For worker `w`:

`sum(operation duration × operation risk score)`

Report total, maximum and threshold excess. This is a scheduling exposure index, not a medical measurement.

### Schedule instability

Report:

- machine assignment changes;
- worker assignment changes;
- operations whose start changes;
- total absolute start-time shift;
- maximum start-time shift;
- unaffected operations changed.

### Recovery solve time

Elapsed solver time for a rescheduling request. Simulation may additionally report time until disrupted orders return to planned completion tolerance.

## 8. Expected project results

The software must produce measured comparisons, not predetermined conclusions. The final academic analysis should be capable of showing:

- whether human-centric modes reduce overtime, workload variation or exposure;
- the delivery or makespan trade-off associated with those reductions;
- whether local repair changes fewer operations than full rescheduling;
- when local repair becomes infeasible or excessively costly;
- how stochastic execution differs from deterministic predictions;
- the estimated operational cost of each schedule.

A null or mixed result is valid if correctly measured. The application must never force the proposed method to appear superior.

## 9. First-release limitations to state openly

- processing times are estimates and may be generated or collected from a small case study;
- fixed setup minutes are supported, while full sequence-dependent setup is future work;
- one worker is assigned per operation;
- ergonomic exposure uses user-entered risk categories;
- interactive solves are bounded by serverless execution limits;
- simulation approximates shop-floor behaviour and is not a certified digital twin;
- recommendations require planner review before operational use.
