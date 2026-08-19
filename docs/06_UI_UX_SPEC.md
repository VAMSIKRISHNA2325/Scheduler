# 06 — Web Interface and User Experience Specification

## 1. Interface principles

- Professional industrial decision-support interface, not a generic admin template.
- Desktop-first for scheduling and analysis; responsive summaries for tablet and phone.
- Every chart has a table or text alternative.
- All destructive or irreversible actions require confirmation.
- Solver and validation states are visible; never leave the user staring at an unexplained spinner.
- Demonstration data and simulated results are clearly labelled.
- Timezone, units and currency are always explicit.
- Human-centred metrics are explained without medical claims.

## 2. Application shell

### Sidebar navigation

1. Dashboard
2. Orders
3. Schedules
4. Disruptions
5. Experiments
6. Master Data
   - Machines
   - Workers
   - Skills
   - Calendars
   - Products & Routings
7. Imports
8. Reports
9. Audit Log — admin only
10. Settings

### Top bar

- active factory selector;
- current factory timezone;
- global quick search optional;
- current user and role;
- notifications for failed runs or validation warnings;
- sign-out.

### Responsive behaviour

- sidebar collapses to icon rail on medium desktop;
- drawer navigation on mobile;
- Gantt pages show a mobile summary and recommend desktop for editing, without blocking read access.

## 3. Authentication page

Route: `/login`

Elements:

- project name and one-sentence purpose;
- email field;
- password field with show/hide control;
- submit button;
- generic invalid-credentials error;
- no public sign-up link;
- optional demo-account guidance controlled by environment, never a hard-coded production password.

States:

- idle;
- submitting;
- invalid credentials;
- inactive account;
- server unavailable.

## 4. Dashboard

Route: `/dashboard`

### KPI row

- active released orders;
- orders at risk in published schedule;
- on-time rate;
- published makespan;
- total scheduled overtime;
- active disruptions.

### Main sections

- published schedule summary;
- upcoming machine maintenance;
- worker overload/exposure warnings;
- latest schedule runs with status;
- urgent actions;
- quick buttons: import orders, create schedule, record disruption.

### Empty state

When no factory data exists, show a setup checklist:

1. create calendars;
2. add machines;
3. add skills and workers;
4. define product routings;
5. add orders;
6. create first schedule.

Admin may load demo data when enabled.

## 5. Machine page

Route: `/master-data/machines`

### Table columns

- code;
- name;
- type;
- calendar;
- hourly cost;
- active;
- next exception;
- compatible operation count;
- actions.

### Create/edit form

- machine code;
- name;
- type;
- calendar;
- hourly cost in INR/hour;
- default setup minutes;
- notes;
- active toggle.

Validation:

- unique code;
- required calendar;
- non-negative costs and setup;
- referenced machine can only be deactivated, not deleted.

## 6. Skills and workers

### Skills route

`/master-data/skills`

Table and modal/drawer form with code, name, description and active state.

### Workers route

`/master-data/workers`

Table columns:

- worker code;
- display name;
- calendar;
- skills summary;
- regular capacity;
- max overtime;
- risk-exposure limit;
- cost;
- active;
- actions.

Worker editor tabs:

1. General
2. Skills
3. Capacity & Cost
4. Calendar Exceptions

Skills use a matrix with levels 1–5 and optional certification expiry. Do not include unnecessary personal information.

## 7. Calendar editor

Route: `/master-data/calendars`

### Weekly pattern editor

For each day:

- add regular segment;
- add overtime segment;
- duplicate prior day;
- clear day;
- detect overlaps immediately.

### Exceptions

- date/time range;
- block or add availability;
- reason;
- list and calendar view.

### Preview

Show expanded availability for a selected date range and timezone. This preview should use the same server utility used by the problem builder.

## 8. Product and routing editor

Routes:

- `/master-data/products`
- `/master-data/products/:productId`

### Product list

- code;
- name;
- family;
- route version;
- operations count;
- active;
- actions.

### Routing builder

Operations shown as an ordered vertical sequence. Each operation editor includes:

- sequence number;
- code;
- name;
- risk score 1–5 with explanatory text;
- machine options table;
- required skill table.

Machine option fields:

- machine;
- setup minutes;
- run minutes per unit.

Skill requirement fields:

- skill;
- minimum level.

Controls:

- add operation;
- move up/down;
- duplicate operation;
- remove with confirmation;
- validate routing;
- save as new route version.

Validation summary must identify operations with no machine option, no required skill or no currently qualified worker. Missing qualified workers may be a warning during product design but becomes a schedule error.

## 9. Orders

Route: `/orders`

### Table columns

- order code;
- product;
- quantity;
- release;
- material ready;
- due;
- priority;
- status;
- routing version;
- latest schedule state;
- actions.

Filters:

- status;
- product;
- due-date range;
- priority;
- unscheduled/late risk;
- search.

### Order form

- order code;
- product;
- quantity;
- release date/time;
- material-ready date/time;
- due date/time;
- priority 1–5;
- late penalty in INR/minute;
- notes;
- draft or release action.

When product is selected, show estimated routing duration range across machine options.

Released order detail shows the immutable routing snapshot and later master-route version separately.

## 10. Import centre

Route: `/imports`

Flow:

1. choose data type;
2. download template;
3. select CSV;
4. upload and validate;
5. inspect header mapping and row preview;
6. view errors grouped by row and error code;
7. choose create-only or upsert-by-code where permitted;
8. commit valid file atomically;
9. show import summary and audit ID.

Do not provide a commit button when any blocking row error exists. Provide downloadable error CSV.

## 11. Schedule list

Route: `/schedules`

Columns:

- name;
- created time;
- algorithm/mode;
- input orders;
- status;
- solve time;
- on-time rate;
- tardiness;
- overtime;
- published badge;
- source schedule for repairs;
- actions.

Filters:

- status;
- algorithm;
- mode;
- published;
- date range;
- source run.

Actions:

- view;
- compare;
- publish if feasible;
- archive;
- export;
- create disruption from published run.

## 12. New schedule wizard

Route: `/schedules/new`

### Step 1 — Orders and horizon

- select released orders individually or by filter;
- planning start date/time;
- horizon days/minutes;
- selected order count and estimated operation count;
- validation of releases and due dates.

### Step 2 — Method

- FCFS;
- SPT;
- EDD;
- Critical Ratio;
- machine-focused optimiser;
- human-centric optimiser.

Show a concise explanation of each method.

### Step 3 — Objective

Visible for optimisers:

- mode cards: Delivery, Worker, Cost, Balanced, Recovery, Custom;
- weight table/slider for custom;
- weights must sum to 100;
- show exact component definitions;
- show warning that instability is zero for a new schedule.

### Step 4 — Solver settings

- time limit constrained by server maximum;
- random seed with generate button;
- search workers limited by environment;
- baseline used for scaling;
- reproducible research mode toggle, setting one search worker.

### Step 5 — Validate

Call validation endpoint and show:

- machines/workers/orders/operations/candidates;
- estimated payload;
- no-candidate errors;
- calendar warnings;
- capacity warnings;
- due dates beyond horizon;
- proceed only when no blocking error.

### Step 6 — Confirm and run

- schedule name;
- final method and weights;
- order count;
- solve limits;
- submit.

### Solving state

Show stages:

1. building snapshot;
2. validating;
3. solving;
4. verifying result;
5. saving.

If the request fails, preserve form inputs and provide request ID.

## 13. Schedule detail

Route: `/schedules/:runId`

### Header

- name;
- status badge;
- algorithm and mode;
- published state;
- source schedule link;
- created by/time;
- solve time;
- seed;
- input hash short form;
- actions.

### Status banners

- optimal;
- feasible but not proven optimal, with gap;
- infeasible;
- time limit without solution;
- failed validation;
- archived.

### KPI cards

- makespan;
- on-time rate;
- total tardiness;
- setup minutes;
- scheduled overtime;
- worker workload range;
- risk exposure excess;
- estimated total cost.

### Tabs

1. Machine Gantt
2. Worker Gantt
3. Operations
4. Orders
5. Workload
6. Objective
7. Validation & Warnings
8. Run Provenance

### Gantt behaviour

- resource rows;
- each assignment is split into a neutral hatched setup phase followed by an order-coloured
  processing phase; the processing bar begins at `start + setupMinutes`, never at the reservation
  start unless setup is zero;
- processing bars labelled order and operation;
- zoom/pan;
- time axis in factory timezone;
- planning-day overview across the full run horizon;
- selected planning-day view with hourly ticks and a labelled day selector;
- filters by order, product, machine, worker and late/on-time state;
- phase-specific tooltip: operation, order, machine, worker, setup start, processing start, end,
  setup/processing duration, risk and frozen/change state;
- legend;
- table alternative with separate setup-start, processing-start and end timestamps plus exact minute
  offsets;
- printable view.

Do not put every bar in a separate React component if performance suffers. Use Plotly or canvas-friendly rendering.

### Orders tab

- order completion;
- due;
- tardiness;
- priority;
- route progress;
- critical late orders.

### Workload tab

- worker utilisation bar chart;
- overtime table;
- exposure index table;
- workload heat map by worker/day;
- text explaining the score is a planning indicator.

### Objective tab

Show raw component, weight, scale, coefficient and weighted contribution. This is essential for explainability.

### Provenance tab

- problem schema version;
- algorithm and objective versions;
- OR-Tools version;
- service version;
- seed;
- search workers;
- time limit;
- input hash;
- download problem snapshot for admin, subject to privacy warning.

## 14. Schedule comparison

Route: `/schedules/compare?ids=...`

### Comparison header

- selected runs;
- warning if snapshots differ;
- choose reference run.

### KPI table

Rows for every required metric. Columns for each run. Show absolute and percentage difference from reference; avoid percentage when reference is zero and show `N/A`.

### Trade-off chart

At least one scatter plot:

- x: weighted tardiness or makespan;
- y: overtime or workload imbalance;
- point labels: methods.

### Operation difference table

For two selected runs:

- order/operation;
- prior/new machine;
- prior/new worker;
- prior/new start/end;
- shift;
- reason.

### Interpretation text

Generate deterministic statements such as:

- “Balanced mode reduced scheduled overtime by X minutes while increasing makespan by Y minutes.”

Use only computed differences; avoid evaluative language like “better” unless based on selected objective.

## 15. Disruption console

Route: `/schedules/:runId/disrupt`

### Step 1 — Current state

- synchronized planning-day, calendar-date and time controls in the factory timezone;
- derived canonical planning minute shown as evidence, never requested as the primary operator
  input;
- block dates/times outside the source run horizon and ambiguous/nonexistent daylight-saving local
  times;
- option to infer completed operations from planned time, clearly labelled;
- ability to record actual completed/in-progress statuses;
- published schedule required or explicit warning.

### Step 2 — Add disruptions

Type-specific forms.

Machine breakdown:

- machine;
- start/end;
- intersection preview;
- interruption policy if needed.

Worker absence:

- worker;
- start/end.

Material delay:

- order;
- new material-ready time;
- reason.

Urgent order:

- create/select released urgent order;
- due and priority summary.

### Step 3 — Preview impact

Display counts and categorized lists:

- completed frozen;
- in-progress;
- directly affected;
- downstream affected;
- unaffected pending;
- resource conflicts;
- no-candidate risks.

### Step 4 — Repair strategy

- local repair;
- freeze-window with minutes;
- full future reschedule;
- compare local and full.

Choose objective mode, default Recovery.

### Step 5 — Results

If comparing strategies, show both run cards and recommendation reason. Link to full comparison.

## 16. Infeasibility page/panel

For infeasible or no-solution runs, show:

- exact solver status;
- validation errors;
- likely capacity bottlenecks;
- frozen-operation conflicts;
- operations lacking candidates;
- horizon issue;
- solver time limit;
- explicit actions: extend horizon, add overtime, change freeze policy, correct master data, rerun diagnostic relaxation.

Never show a blank Gantt or generic “something went wrong” for a known infeasibility.

## 17. Experiments

Route: `/experiments`

First release UI supports small interactive experiments only:

- select a schedule;
- choose processing distribution;
- variability;
- rework probability;
- fixed disruptions;
- 1–10 replications;
- base seed;
- run.

Result:

- mean, standard deviation and 95% confidence interval;
- planned versus simulated makespan, tardiness, on-time rate and overtime;
- replication table;
- scenario and seed provenance.

Large factorial experiments are run through documented research scripts, and summarized results may be imported for reporting.

## 18. Reports

Route: `/reports`

Reports:

- method comparison;
- machine utilisation;
- worker workload/overtime;
- order delivery;
- disruption history;
- estimated cost.

Each report has filters, visible assumptions, CSV export and print view.

## 19. Audit log

Admin route: `/audit`

Columns:

- time;
- user;
- action;
- entity;
- summary;
- request ID.

Filter by date, user, action and entity. Do not display secrets or full password data.

## 20. Settings

Route: `/settings`

Sections:

- factory identity/timezone/currency;
- default horizon and solver limit;
- labour and overtime multipliers;
- default objective mode;
- demo-data control — admin only and environment gated;
- users and memberships — admin only.

## 21. Loading, error and empty states

Every data page needs:

- skeleton or bounded spinner;
- empty state with next action;
- retryable network error;
- permission error;
- not-found state;
- stale-version conflict state for edits.

Schedule solving errors preserve the request configuration. Route-level error boundaries log request IDs.

Authenticated route skeletons are layout-specific spatial contracts, not generic card grids. The
nearest `loading.tsx` must preserve the destination's heading/action placement, top-level container
order, column proportions, major panel height and responsive stacking behavior. Reuse the loaded
page's production layout classes so later layout changes apply consistently. Skeletons do not show
invented counts/statuses, duplicate the persistent application shell or fetch protected data. Their
surfaces are decorative, the page exposes one `aria-busy` main landmark and one concise status, and
shimmer respects reduced motion.

The root loading boundary is the exception because it can appear before the authenticated layout
has resolved after sign-in. On application routes it must reserve the complete planner shell
(sidebar, top bar and dashboard-shaped content) so the authenticated interface does not jump in from
a detached centered placeholder. On public account routes it must instead reserve the two-panel
authentication layout. Route selection may use only the pathname; neither fallback loads session
data or displays invented factory/user values.

## 22. Accessibility acceptance checks

- all fields have programmatic labels;
- all dialogs trap and restore focus;
- keyboard-only user can create an order and schedule;
- chart data is available in a table;
- tooltips are not the only source of data;
- focus indicators visible;
- status uses text/icons in addition to colour;
- form errors associate with fields;
- motion respects reduced-motion preference;
- automated accessibility test on main pages plus manual keyboard review.

## 23. Visual consistency

Codex should create design tokens for:

- spacing;
- typography;
- borders/radii;
- shadows;
- status colours;
- chart palette;
- density modes.

Use a restrained industrial dashboard style. Avoid ornamental animations, oversized gradients or marketing-page visuals inside the planner workspace.
