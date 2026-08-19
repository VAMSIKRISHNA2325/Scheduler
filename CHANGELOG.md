# Changelog

## Product design DNA and UI/UX playbook (Unreleased)

- added a portable owner-preference brief that turns the project's accumulated usability feedback
  into reusable interaction, layout, loading, error, chart, responsive and accessibility rules;
- documented the concrete request-to-change history, clearly separating directly observed
  preferences from inferred design principles so another AI can adapt the guidance instead of
  cloning this application's screens or palette;
- included a project-audit workflow, anti-pattern list, definition-of-done checklist, adaptation
  worksheet and a ready-to-paste kickoff prompt for applying the owner's design character to another
  project.

## UX failure and empty-state hardening (Unreleased)

- replaced the authenticated three-card loading fallback with layout-faithful route skeletons for
  all 20 page destinations; recovery now preserves its heading, five-step strip, factory clock,
  evidence/count rows, full panel and actions across desktop and mobile loading transitions;
- replaced the separate post-login root placeholder with a path-aware bootstrap skeleton that
  preserves the planner sidebar, top bar, dashboard KPIs and asymmetric workspace before Auth
  context resolves, while public account routes retain their two-panel authentication geometry;
- replaced the recovery console's abstract `currentMinute` entry with synchronized factory-local
  planning-day, date and time controls, while retaining the derived integer minute as visible API
  evidence and rejecting out-of-horizon or ambiguous local times;
- added an administrator-only selected-schedule delete workflow that archives immutable run
  evidence, unpublishes the selected plan, records the action and removes archived runs from active
  list/dashboard views;
- replaced the Gantt's minute-only x-axis presentation with a factory-timezone planning-day
  overview and an hourly selected-day view, including responsive 44px controls and half-open event
  filtering at day boundaries;
- separated each Gantt reservation into a hatched setup phase and an order-coloured processing
  phase, added explicit setup/processing start evidence to hover, keyboard labels and the Operations
  table, and conservatively rounded second-level release/calendar boundaries so work cannot be
  scheduled before a real timestamp;

- standardized schedule resource labels on the `code · name` format across detail, comparison and
  recovery views, replacing the inconsistent slash separator;
- centralized user-facing request failures, diagnostics, form statuses and empty states so failed
  or absent data is explained inline with stable recovery guidance and request metadata;
- changed recovery and simulation validation messages to identify known machines, workers, orders
  and operations by operator-facing business codes instead of internal persistence IDs.

## Unreleased — 2026-08-12

### Initial project concept document

- added a concise, professional three-page Word proposal for the first faculty meeting, covering the
  problem statement, proposed storyboard, basic system flow, phased student approach and questions
  for supervisor guidance;
- applied the selected Ocean Depths theme and kept all language explicitly at initial-proposal level;
- added a reproducible local DOCX generator and verified the Word package structure, page breaks,
  required content and Python syntax without adding a runtime application dependency.
- expanded the proposal with a fourth-page conceptual schema and an eight-step scheduling/recovery
  process flow, while keeping both diagrams intentionally basic for a first faculty discussion.

### Calendar workflow reflow

- reordered the calendar page into a full-width creation → saved records → overrides workflow in
  semantic document order;
- changed the wide creation form to seven horizontal weekday columns with visible Start, End and
  Type labels, while preserving the readable compact layouts at intermediate and mobile widths;
- removed sticky side-panel behavior and normalized spacing between the three calendar containers;
- verified with frontend formatting, lint, strict type-check, all 71 unit tests, a production Next.js
  build and the repository boundary guard.

### Product routing workspace reflow

- moved the product routing editor into the wide left-hand primary column and the product table into
  the narrower right-hand reference column;
- compressed wide operation editors into three logical field rows with a form-container breakpoint,
  reducing repeated vertical scrolling as operations are added while retaining the existing narrow
  layout on smaller screens;
- moved Add operation from the moving end of the operation stack into a sticky 44px routing toolbar
  with an accessible live count, keeping repeated additions within reach;
- kept visual and keyboard field order aligned and disabled sticky positioning for the tall routing
  form so page scrolling remains predictable;
- verified with frontend formatting, lint, strict type-check, all 71 unit tests, a production Next.js
  build and the repository boundary guard.

### Calendar editor mobile visibility

- made weekly calendar day rows respond to the form panel's available width, keeping full time and
  segment-type values visible even when viewport media queries are not representative of the panel;
- introduced explicit Start, End and Type labels in the narrow layout, 44px controls and a
  single-column weekly preview while preserving the compact desktop editor;
- verified with frontend formatting, lint, strict type-check, all 71 unit tests and a production
  Next.js build.

### Dashboard icon alignment

- centered dashboard quick-action symbols inside fixed-size icon slots, separated icon/text layout
  from inline baselines, and normalized trailing-arrow dimensions;
- converted every setup-readiness row from an arrow-only link into a full-width accessible link with
  row-level hover, focus-visible, pressed and touch feedback;
- preserved accessible link names, touch-target sizing and the established restrained industrial
  visual language;
- verified with frontend formatting, lint, strict type-check, all 70 unit tests and a production
  Next.js build.

### Brandimarte MK03 production dataset

- vendored the MIT-licensed MK03 FJSP instance with a strict parser and manifest separating original
  benchmark fields from deterministic synthetic workers, skills, calendars, costs, due dates,
  setup times and ergonomic-risk categories;
- added a pure human-layer generator with 12 invariant groups, exactly three qualified workers per
  operation and a bounded 1,353-candidate scheduling problem;
- added an environment-gated, idempotent, `MK03-`-prefix-scoped loader, exact verifier and
  immutable-schedule-aware reset preflight without changing `seed.sql` or migrations;
- passed 189 backend tests, all static/boundary gates, a clean local schema reset and all 46 pgTAP
  assertions; persisted real local EDD and CP-SAT evidence;
- seeded and exactly verified production, then persisted FEASIBLE EDD run
  `a0f7c555-e7a6-4305-939c-9ee1b3aec0dd` with 447-minute makespan, 44-minute tardiness and a
  1,516-basis-point workload range. These are generated instance metrics, not generalized claims.

### Production Gantt redesign

- rebuilt schedule evidence as a dense machine production timeline with order/operation labels,
  keyboard-focusable Plotly marks, persisted recovery/event overlays and non-colour change/freeze
  cues;
- integrated backend-calculated worker utilization, busy time, exact overtime and exposure evidence
  beside the machine flow without deriving false horizon capacity from per-day master values;
- added a synchronized reference-versus-compared timeline that labels source-linked recovery only
  when the persisted relationship proves it and keeps the exact operation-difference table;
- added responsive internal chart scrolling, 44px controls, visible focus, semantic capacity tables
  and a 200-operation bounded-rendering regression test without a new runtime dependency;
- verified the result with 70 frontend tests and a real local authenticated browser flow that
  created and rendered a 132-operation schedule on desktop/mobile and compared two runs;
- deployed the frontend-only release to Vercel production as
  `dpl_9aGcQ9oxPkXBGKFnCADyAAnGhkfn`; inspected Next functions remain in `sin1`, public route/security
  smoke passed, and no unsupported hosted authenticated visual-performance claim was made.

### Navigation latency remediation

- co-located both Vercel function projects with Singapore Supabase (`sin1` /
  `ap-southeast-1`) and enabled Fluid Compute while preserving the backend 50-second limit;
- request-memoized authenticated app context, removed dashboard bootstrapping from non-dashboard
  routes and parallelized independent resource loads without shared stale caching;
- added accessible route skeletons, nested active/pending navigation, reduced-motion support,
  44px targets and mobile-menu closure without serializing access tokens to a client shell;
- collapsed principal and dashboard reads to one statement each and replaced hard-coded factory
  timezone/currency with database values;
- moved OR-Tools and SimPy imports off ordinary startup/read paths while keeping `/version` as the
  explicit OR-Tools load proof;
- added deterministic import/query/contract/navigation tests and a credential-gated hosted
  desktop/mobile p95 measurement spec;
- made the repository guard's frontend build reproducible with fixed non-secret localhost Auth/API
  public values, and made the Playwright runner own and clean up its Next child process on Windows.

Backend checks pass with 189 tests; frontend checks pass with 70 unit tests, a production build and
10 public Playwright tests. Ten credential-gated browser tests skip locally. Production public
first-invocation and health measurements are recorded in `.agent/EXECPLAN.md`; authenticated sidebar
p95 is intentionally not claimed until temporary credentials run the hosted measurement spec.

## 0.1.0-rc.1 — 2026-08-10

First integrated release candidate for the human-centric production scheduling prototype.

### Included

- Supabase SSR authentication with PostgreSQL-backed factory roles and FastAPI-only operational data;
- timestamped Supabase migrations, RLS/grant denial, deterministic demo bootstrap and immutable order snapshots;
- FCFS, SPT, EDD and Critical Ratio baselines plus independently validated OR-Tools CP-SAT schedules;
- normalized delivery, stability, human-centric and modelled economic objectives with inspectable provenance;
- disruption impact preview, immutable local/full repair alternatives and factual change explanations;
- bounded seeded SimPy execution and a resumable offline research experiment pipeline;
- Next.js master data, orders/imports, schedule Gantt/comparison, recovery and simulation workspaces;
- OpenAPI-generated strict TypeScript contracts and two Vercel project roots (`frontend/`, `backend/`);
- request/solver bounds, exact CORS, nonce CSP, refresh-once sessions, compute concurrency admission,
  CSV safeguards, admin audit view and cross-factory authorization tests.

### Release constraints

- Hosted Supabase migration, pooled connection and cloud login verification require project credentials.
- Git SHA, clean-clone and Git-triggered deployment evidence require repository metadata.
- Concurrent Vercel builds and Skew Protection are paid recommendations and are not enabled without
  explicit billing approval; source deployments remain the supported path.
- Performance and research claims are limited to outputs generated by the committed benchmark and
  experiment commands recorded in `.agent/EXECPLAN.md`.
