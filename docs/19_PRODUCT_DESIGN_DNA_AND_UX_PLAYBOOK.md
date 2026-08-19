# Product Design DNA and UI/UX Playbook

## Purpose

This document captures the product-design preferences that emerged while building the Human-Centric
Production Scheduler. It records the questions and usability problems raised by the owner, the
changes those observations produced, and the broader principles behind those decisions.

Give this file to an AI before it plans or changes another application. It should learn the owner's
working style and usability expectations, then adapt them to the new product's users, workflows,
domain and visual identity.

This is a UI/UX and product-usability brief. It is not a cybersecurity or penetration-testing plan.

## How to interpret the guidance

The evidence has two confidence levels:

- **Observed preference** means the owner directly requested, corrected or approved the behavior.
- **Inferred principle** means the rule was generalized from repeated feedback and accepted changes.
  Validate it against the new product instead of treating it as an immutable visual requirement.

Do not clone Scheduler screen-for-screen. Preserve the decision-making style behind it. In
particular, the current cream, evergreen and rust visual language is a useful accepted reference,
not a mandatory palette for every future product.

---

## 1. One-page design profile

The owner prefers software that is:

- professional without looking like a generic administration template;
- practical and workflow-oriented rather than decorative;
- easy for a first-time customer or operator to understand;
- information-rich on desktop without becoming cramped;
- fully usable on narrow screens rather than merely scaled down;
- honest about data, status, uncertainty and performance;
- responsive both technically and psychologically;
- explicit about time, timezone, units, roles and consequences;
- forgiving when something fails, with a clear route to recovery;
- polished in small physical details such as alignment, spacing and click targets;
- accessible by keyboard, touch and assistive technology;
- designed around human concepts instead of database or implementation concepts.

The central taste can be summarized as:

> Build a calm, trustworthy working tool. Put the user's next task where they expect it, make the
> whole visible control behave as one control, explain what the system is doing, and never trade
> correctness or clarity for visual novelty.

## 2. Priority order for design decisions

When two improvements compete, use this order:

1. **Truth and correctness** — the interface must not misrepresent data, timing, status or impact.
2. **Task completion** — the primary workflow should require the least avoidable effort and scroll.
3. **Accessibility and control** — keyboard, touch, labels, focus and non-colour cues are mandatory.
4. **Actual and perceived responsiveness** — acknowledge actions quickly and avoid disruptive layout
   replacement.
5. **Error recovery** — explain the problem, preserve work and provide the next safe action.
6. **Responsive readability** — use available width well without clipping or horizontal page
   overflow.
7. **Visual polish** — alignment, hierarchy, typography, spacing and restraint complete the
   experience.

Visual polish must reinforce the first six priorities, not compete with them.

---

## 3. Product character and the owner's working style

### Observed preferences

- The product should feel professional and suitable for customers, operators and academic review.
- Screens should follow the user's work sequence, not the developer's data structure.
- Common tasks should be easier to reach than records, history and supporting evidence.
- Human-friendly inputs are preferred over internal values. A user should choose a day, date and
  time rather than calculate “minutes from planning start.”
- Dense analytical screens are acceptable when the hierarchy remains readable.
- First-meeting documents should be short, basic, visual and polished; they should not pretend an
  early concept is a final architecture.
- Once a direction is clear, implementation should proceed autonomously without repeated routine
  confirmation.
- If evidence disproves an assumption, correct or revert the mistaken part precisely.

### Inferred character

- The owner evaluates interfaces by using them, not by looking only at a design mock-up.
- Scroll distance, target size, alignment and loading movement are treated as real product quality,
  not cosmetic details.
- Visible operational evidence builds trust; excessive implementation detail in the primary flow
  reduces it.
- The preferred aesthetic is restrained, industrial and editorial rather than playful, glassy or
  marketing-led.
- Concrete before/after evidence is more persuasive than abstract claims such as “improved UX.”

### How an AI should collaborate with this owner

- Inspect the current product before proposing changes.
- Show how a recommendation reduces a real user cost: confusion, waiting, scrolling, re-entry,
  mis-taps or false interpretation.
- Lead with the outcome and use concise reasoning.
- Do not repeatedly ask about routine implementation details once the intended outcome is clear.
- Do not agree with an inaccurate assumption merely to be agreeable. Check the data and explain the
  evidence.
- When the owner corrects an assumption, revert only the affected change; retain independent fixes
  that remain correct.
- Report what was actually tested and measured. Do not convert targets into claimed results.

---

## 4. Visual language

### Accepted reference from Scheduler

The current product established a restrained industrial/editorial system:

- warm grid-paper background;
- cream and white working surfaces;
- deep evergreen/ink text and shell surfaces;
- rust/oxide primary actions;
- teal positive and navigational signals;
- amber warnings and red destructive states;
- IBM Plex Sans for readable interface copy;
- IBM Plex Mono for codes, metadata, kickers and tabular evidence;
- thin borders, subtle shadows and modest radii;
- compact uppercase kickers followed by a strong page title and one explanatory paragraph;
- purposeful, limited motion.

Reference tokens in this project include:

```css
--ink: #13231f;
--paper: #f4f1e9;
--surface: #fffcf4;
--oxide: #9b3d24;
--signal: #1f6e5a;
--warning: #8a5a10;
--danger: #a7372d;
--focus: #006bd6;
```

### Reusable visual rules

- Choose a clear visual point of view that fits the new product's domain.
- Use semantic design tokens rather than one-off colours in individual components.
- Keep the working application calmer than its public marketing pages.
- Use hierarchy through spacing, type, borders and weight before adding decoration.
- Use monospaced or tabular figures for codes, dates, durations, money and metrics where helpful.
- Use one coherent vector icon family and consistent stroke weight.
- Give primary, secondary, destructive, pending and disabled actions visibly different roles.
- Use motion to communicate state or continuity, not as ornament.

### Avoid

- generic purple-on-white AI gradients;
- glassmorphism that reduces surface readability;
- arbitrary card grids unrelated to the workflow;
- excessive rounded containers and heavy drop shadows;
- emoji used as structural interface icons;
- decorative animation that delays input or distracts from evidence;
- marketing-scale hero typography inside an operational workspace;
- colour as the only signal of status.

---

## 5. Interaction surfaces and icon geometry

### Whole-surface interaction

If a visible row, card or tab represents one action, the entire surface must activate it. A trailing
arrow is a directional cue, not the only clickable area.

Implementation expectations:

- use one semantic link or button around the complete surface;
- provide hover, pressed, pending and visible focus feedback;
- use `cursor: pointer` for clickable web surfaces;
- keep the interactive target at least 44 × 44 px;
- keep at least 8 px between adjacent touch targets;
- ensure the accessible name describes the action and, when useful, its status;
- do not nest conflicting interactive controls inside a single clickable surface.

### Icon alignment

- Put leading icons in fixed-size centred slots instead of allowing inline baselines to position
  them accidentally.
- Give every SVG explicit width and height.
- Normalize trailing-arrow dimensions across sibling rows.
- Separate icon geometry, text flow and trailing actions into distinct layout regions.
- Use the same filled/outline language and stroke width at the same hierarchy level.
- Mark a decorative icon hidden from assistive technology when adjacent text already supplies the
  meaning.
- Give icon-only buttons a visible tooltip and accessible label.

Subtle icon misalignment is considered a product-quality issue because it makes the interface feel
uncontrolled even when its functionality is correct.

---

## 6. Information architecture and page layout

### Workflow order

Place containers in the order the user performs the task. Use actual document/DOM order rather than
CSS-only reordering so visual order, keyboard order and mobile stacking remain consistent.

Preferred pattern:

1. create or edit the primary item;
2. review existing records or results;
3. manage exceptions, overrides or history.

### Primary and secondary columns

On wide screens:

- give the repeated creation/editing workspace the dominant column;
- place reference lists, records and summaries in a narrower supporting column;
- use width to reduce avoidable vertical repetition;
- keep the visual and keyboard field order identical.

On narrow screens:

- stack in semantic document order;
- preserve labels and complete values;
- avoid page-level horizontal scrolling;
- make the primary task appear before supporting records.

### Repeated editors

For forms where users repeatedly add operations, steps, rules or line items:

- keep “Add item” in a stable local toolbar rather than at the moving bottom of the list;
- show a live item count;
- group each repeated item into logical rows on wide screens;
- keep move, duplicate and remove actions close to that item;
- avoid making a form taller than the viewport sticky;
- preserve a predictable normal page scroll.

### Component-aware responsiveness

A component may be narrow even on a wide viewport. Use container queries or equivalent
component-aware logic when controls live inside resizable columns, drawers or side panels. Viewport
media queries alone are insufficient when they allow inputs or select values to be clipped.

---

## 7. Forms and operator input

- Every field has a persistent visible label connected programmatically to the control.
- Place short help text where it prevents a specific error; avoid instructional clutter everywhere.
- Use native date, time, number and select controls when they provide reliable keyboard and mobile
  behavior.
- Keep mobile text and input sizes large enough to avoid browser zoom and mis-taps.
- Ensure control height is at least 44 px.
- Never allow time values, option names or units to be visually clipped.
- Show timezone beside local dates and times.
- Show currency and units next to values rather than relying on user memory.
- Group related values horizontally on wide screens and stack cleanly on narrow screens.
- Synchronize related controls, such as planning day and calendar date.
- Reject impossible, ambiguous or out-of-range values. Never silently clamp or reinterpret them.
- When the system needs a canonical representation, accept the human representation and display the
  derived canonical evidence secondarily.
- Validate after the user has had a chance to finish the field, not destructively on every
  keystroke.
- Put a field error beside its field, focus the first invalid field after submission, and preserve
  the rest of the entered data.
- Disable a submitting action, show progress and prevent accidental duplicate submission.
- A failure must never use success styling or a success announcement role.

### Preferred human-to-system translation

```text
Human input:    Day 2 · Wednesday, 12 August · 08:30 · Asia/Kolkata
System evidence: Planning minute 1,470 of 10,080
API value:       1470
```

The human value is primary; the implementation value remains available for transparency and
support.

---

## 8. Navigation and perceived performance

The owner explicitly rejected navigation taking roughly 15 seconds. Improving this experience
requires both actual performance work and immediate, truthful feedback.

### Experience targets

- visible click feedback within 100 ms;
- warm sidebar click-to-heading p95 of 1.5 seconds or less;
- first observed cold/post-deployment navigation of 5 seconds or less.

These remain targets until an actual measurement run produces evidence. Measure cold and warmed
behavior separately.

### Interaction rules

- Keep the application shell and primary navigation stable during route changes.
- Highlight the current route with text/shape/weight as well as colour.
- Use `aria-current="page"` for the active destination.
- Show a bounded pending cue or destination skeleton quickly.
- Delay very small pending indicators slightly when needed to prevent flicker on instant routes.
- Close mobile navigation when the pathname changes.
- Preserve the user's filter, scroll and input state when appropriate.
- Do not rely only on hover; mobile and keyboard users need equivalent feedback.

### Engineering rules that affect UX

- Deduplicate authentication and context bootstrapping within a request.
- Do not fetch dashboard data for unrelated pages.
- Run independent requests concurrently when ordering is unnecessary.
- Keep user-specific operational data fresh; do not create unsafe shared caching to make a screen
  appear fast.
- Load heavy visualization or scientific libraries only on routes that need them.
- Locate compute near the database when deployment architecture permits it.
- Keep tokens and private context out of client navigation components.
- Do not reduce request timeouts and call that a performance improvement.
- Do not claim a latency target passed because a health endpoint was fast; measure the real user
  journey.

---

## 9. Loading states as spatial contracts

This is one of the strongest observed preferences.

A skeleton must prepare the user for the destination that will replace it. A generic heading block
and three arbitrary cards create a psychological discontinuity when the actual screen has a progress
strip, wide workflow panel, filters or an asymmetric grid.

### Route-loading rules

- Keep the persistent authenticated shell visible.
- Render only the destination content inside a route loader.
- Match the loaded page's:
  - heading and action placement;
  - container order;
  - column proportions;
  - major panel heights;
  - filter, tab, progress and KPI positions;
  - responsive stacking order.
- Reuse the real page's layout wrappers/classes where practical so loader and destination evolve
  together.
- Use the nearest route-level loading boundary for structurally different destinations.
- Never display fabricated counts, statuses, factory names, users or results.
- Mark decorative skeleton surfaces `aria-hidden="true"`.
- Expose one `main` landmark with `aria-busy="true"` and one concise `role="status"` message.
- Respect `prefers-reduced-motion`; shimmer must not be mandatory.
- Avoid skeleton elements that animate layout dimensions and cause cumulative layout shift.

### Post-login bootstrap

The first loading state after login is distinct from an ordinary route transition:

- reserve the real application shell, sidebar, top bar and expected landing-page geometry;
- leave user, factory and role content as neutral skeleton surfaces;
- use the public two-panel authentication layout for login/recovery routes;
- choose the layout from safe route information only, not from serialized secrets or invented
  identity values.

### Verification

Compare skeleton and loaded destination in a real browser at desktop and approximately 390 px mobile
width. Inspect anchor positions, container widths, panel order, overflow and final content shift.

---

## 10. Errors, empty states and feedback

### Useful failure anatomy

A failure should provide, where known:

1. a plain-language title;
2. what could not be completed;
3. the cause or category without unsupported speculation;
4. a specific next action;
5. retry when retry is safe and useful;
6. a labelled error code or request ID for support.

Example:

```text
The schedule could not be created.
The service returned an unexpected response before the run was saved.
Try once more. If it happens again, contact your factory administrator and share request
ID 7f42…
```

Do not say “the backend is unavailable” unless evidence proves that specific condition.

### Scope failures locally

If one independent panel fails, keep the rest of the loaded page usable. For example, a failure to
load calendar overrides should not remove the calendar creator and saved-calendar list.

Use a full-page failure only when the page genuinely cannot function without the missing context.

### Empty states

An empty state should explain:

- what is missing;
- why that data matters;
- the next valid action;
- any permission or prerequisite preventing that action.

Do not leave a header-only table, blank chart or unexplained “0 items” chip. When there is no data,
replace misleading visualization chrome with guidance.

### Status semantics

- neutral empty state: no alert role and no success colour;
- successful action: `role="status"` or another polite announcement;
- failure requiring attention: `role="alert"` and danger styling;
- warning: warning icon/text plus colour;
- pending: visible label or fixed-size cue, not only opacity;
- disabled: semantic disabled state plus visible reduced emphasis.

### Technical identifiers

- Show known entities as `CODE · Name`.
- Prefer order, operation, worker and machine codes over UUIDs.
- If no human identifier can truthfully be resolved, show a shortened labelled reference rather
  than silently inventing one.
- Keep full technical provenance in detailed evidence views, downloads or machine-readable data.
- Label hashes and request IDs and render them as secondary evidence.

---

## 11. Data visualization and Gantt behavior

The preferred visualization model combines operational overview, focused detail and exact textual
evidence.

### Time comprehension

- Default to a day-level overview across the planning horizon.
- Offer an hourly view for one selected planning day.
- Label the factory timezone.
- Keep canonical minute offsets internally; presentation changes must not alter scheduling
  semantics.
- Use half-open interval behavior consistently at day boundaries.
- Show exact dates/times in hover, keyboard labels and the table alternative.

### Phase accuracy

Do not render one bar if it causes users to misinterpret two different phases. For a scheduled
operation:

- setup is a neutral, patterned segment;
- processing begins at `reservation start + setup duration`;
- processing uses the order/category colour;
- hover and keyboard copy identify setup start, processing start and end;
- the table contains the same values.

This prevents an operation reserved at 08:00 with ten minutes of setup from looking as if processing
began at 08:00.

### Evidence and accessibility

- Provide filters relevant to the domain, such as machine, worker or day.
- Keep the legend close to the visualization.
- Use patterns, labels or outlines in addition to colour for changed/frozen/setup states.
- Make interactive marks keyboard reachable and meaningfully labelled.
- Do not make hover the only source of exact data.
- Provide a semantic table alternative sourced from the same data.
- Show a useful empty state when a selected day or resource has no work.
- Use internal chart scrolling for dense data instead of overflowing the whole page.
- Resize charts for print and remove application chrome from print layouts.
- Distinguish missing metrics from zero; render “not reported” when the backend did not supply a
  value.

### Truth before visual convenience

Investigate apparent timing anomalies before changing source calendars or solver behavior. In this
project, an initial belief that work should begin at 08:30 was corrected after evidence showed the
factory calendar began at 08:00. The mistaken 08:30 follow-up was reverted, while the independently
correct setup-versus-processing visualization remained.

---

## 12. Responsive behavior

The application may be desktop-first for complex planning, but mobile access must remain complete
and readable.

- Design wide and narrow layouts deliberately; do not merely squeeze desktop CSS.
- Verify at approximately 375–390 px, tablet width, standard desktop and wide desktop.
- Keep the page free of horizontal overflow.
- Allow a bounded chart/table region to scroll internally when dense evidence requires it.
- Keep controls inside the viewport and at least 44 px high.
- Keep full values visible in time and select controls.
- Stack in semantic DOM order.
- Avoid desktop `flex-basis`, fixed height or minimum width values that create large mobile gaps.
- Keep navigation available on deep pages.
- Close a mobile drawer after navigation.
- Preserve the browser's ability to zoom.
- Test portrait and landscape when forms or charts are central to the workflow.

---

## 13. Accessibility baseline

Every project adapted from this playbook should provide:

- a skip-to-content link for navigation-heavy layouts;
- logical heading and landmark order;
- full keyboard access for primary workflows;
- visible `:focus-visible` treatment;
- programmatically associated field labels and errors;
- minimum 44 × 44 px interactive targets;
- text/icon/shape in addition to colour for status;
- `aria-current` for active navigation;
- accessible pending and completion announcements;
- dialogs that trap focus, support Escape where appropriate and restore focus to the trigger;
- table or textual alternatives for charts;
- keyboard-reachable chart evidence when chart marks are interactive;
- reduced-motion support;
- adequate text, icon, border and focus contrast;
- no inaccessible action hidden behind hover alone.

Accessibility is part of professional polish, not a final optional pass.

---

## 14. Destructive and administrative actions

- Enforce permission in the backend; hiding a control is only a user-experience aid.
- Show destructive actions only to the appropriate role.
- Require explicit selection so the target is unambiguous.
- Keep the destructive action visually and spatially separate from ordinary navigation.
- Explain whether the action deletes, archives, unpublishes or preserves evidence.
- Use an accessible confirmation dialog.
- Put initial focus on the safe action, normally Cancel.
- Trap focus, support Escape and restore focus after close.
- Disable repeated submission while the action is pending.
- Provide clear success or failure feedback.
- Prefer auditable archival when immutable evidence must be retained.
- Record the action in the relevant audit history.

The visible label can use familiar customer language such as “Delete selected,” while the dialog
must explain if the underlying safe behavior is archival rather than physical erasure.

---

## 15. Authentication and account-flow usability

Account flows should feel like part of the deployed product rather than infrastructure plumbing.

- Recovery links must return to the real deployed application, never localhost in production.
- Keep recovery responses generic so the interface does not reveal whether an account exists.
- Explain expired or invalid links and provide a clear route to request another.
- Verify the recovery session before accepting a new password.
- Display the password requirements before submission.
- Clear sensitive form fields after use.
- End successful recovery in an understandable sign-in state.
- Make login, forgot-password and reset-password pages mobile and keyboard usable.
- Do not expose raw provider errors, tokens or configuration.

---

## 16. Stakeholder documents and early presentations

For an initial professor, customer or stakeholder meeting, prefer a concise professional artifact
with:

1. the problem in plain language;
2. the people affected;
3. a short storyboard;
4. a basic system flow;
5. a conceptual schema/information flow;
6. a phased implementation approach;
7. evaluation ideas;
8. focused questions for feedback.

Keep diagrams readable and basic. Label the document as a proposed direction when the design is not
final. A polished DOCX, PDF or slide deck is valuable, but excessive technical depth at the first
meeting is not.

---

## 17. Conversation-to-design evidence

| Owner's observation or request | Change made in Scheduler | Reusable lesson |
| --- | --- | --- |
| “The logos or symbols are not properly aligned.” | Quick-action SVGs received fixed centred icon slots and normalized trailing arrows. | Alignment should be controlled by layout geometry, not font baselines. |
| “Make the whole respective tab responsive, not only next arrow.” | Each setup row became one full-width semantic link with hover, focus, pressed and touch feedback. | The affordance and hit target must cover the same visible surface. |
| Calendar inputs were “not visible properly.” | Narrow day rows became labelled Start/End controls plus a full-width Type selector using container queries. | Components must respond to their actual container and never clip native values. |
| Repeated product operations forced long scrolling. | The routing editor moved to the wide primary column, operations became denser and Add operation moved to a stable toolbar. | Give the frequent task the space and stable controls; minimize repeated-task scroll cost. |
| Calendar creation was vertical and secondary. | Page order became Create → Saved records → Overrides, with a horizontal wide-screen creator. | Container order and proportions should mirror the workflow. |
| Tab changes took nearly 15 seconds. | Request duplication was removed, independent reads were parallelized, deployments were colocated and navigation gained immediate feedback. | Improve actual latency and perceived continuity; do not hide slowness with shorter timeouts. |
| The owner selected Gantt directions “1+3+5.” | The product combined machine timeline, worker-capacity evidence and synchronized schedule comparison. | Combine overview, human impact and before/after evidence in one coherent model. |
| The Gantt showed only minutes. | It gained planning-day overview and hourly detail for a selected day. | Use progressive disclosure and domain time vocabulary. |
| A process appeared to start too early. | Setup and processing were separated into truthful phases. | Visualization must express the real state model, not merely draw attractive bars. |
| The owner corrected the assumed 08:30 opening to 08:00. | Only the incorrect calendar edits were reverted; phase-accurate rendering remained. | Check evidence, accept corrections and revert precisely. |
| Recovery asked for a minute offset. | It now asks for planning day, date and factory-local time and shows the derived minute. | Ask for human values and expose canonical values as evidence. |
| Loading boxes did not match final placement and caused a “psychological effect.” | All authenticated routes received layout-faithful skeletons using their real structures. | Loading geometry is part of the user contract. |
| The first post-login loader still looked generic. | The root loader now reserves the actual planner shell/dashboard or the public Auth layout. | Bootstrap loading needs the same continuity as route loading. |
| The owner requested admin deletion of a selected schedule. | One selected row enables an admin-only confirmed archival workflow with focus management and audit retention. | Dangerous actions need role, target, consequence and recovery safeguards. |
| A reset link opened localhost. | A complete deployed forgot/reset-password flow and correct callback behavior were added. | Infrastructure-backed account flows must still be usable product journeys. |
| Raw UUIDs and opaque “backend unavailable” messages were confusing. | Shared diagnostics use business codes, honest failure categories, actions and labelled request IDs. | Technical evidence belongs in a clear support path, not as the primary explanation. |
| Empty/infeasible screens showed blank tables or misleading success styling. | Shared neutral empty, warning, error and success components replaced handwritten fragments. | Empty, warning, success and failure are different semantic states. |
| A raw 64-character snapshot hash was prominent. | It became a labelled, shortened secondary value with full provenance elsewhere. | Keep technical trust evidence without letting it dominate the task. |
| The first professor meeting needed a short project story. | A concise professional proposal added storyboard, system flow and conceptual schema/process flow. | Match artifact detail to the audience and maturity of the decision. |

---

## 18. Anti-patterns to reject during review

Reject or revise a design when it contains any of the following:

- an arrow-only click target inside a row that visually looks clickable;
- inconsistent icon slots, sizes or baselines;
- repeated forms whose main action moves farther away with every added item;
- tall sticky forms that fight normal page scrolling;
- generic loading cards unrelated to the destination layout;
- a post-login placeholder that does not resemble the application shell;
- clipped time values, select values or units;
- raw offsets, UUIDs or hashes where a meaningful label is available;
- status communicated only with red/green colour;
- an error rendered in green success styling;
- a full-page failure when only one panel failed;
- a blank chart or header-only table for an empty state;
- silent clamping, fallback or relaxation of user input or business constraints;
- a shortened timeout presented as a speed improvement;
- unmeasured performance described as achieved;
- destructive controls visible to the wrong role;
- a confirmation dialog that does not explain the consequence;
- charts whose hover tooltip is the only exact evidence;
- mobile layouts that simply shrink desktop dimensions;
- flashy effects that reduce operational readability;
- changes based on an unverified assumption about the source data.

---

## 19. How another AI should apply this playbook

### Step 1 — Audit the new project

Before editing, inspect:

- target users and permissions;
- top five user journeys;
- repeated tasks and current scroll/click cost;
- current navigation and loading behavior;
- form density and narrow-container behavior;
- error, empty, success and permission states;
- charts and their exact data alternatives;
- design tokens and reusable components;
- accessibility conventions;
- measured performance and known constraints.

### Step 2 — Build a friction inventory

For each important journey, record:

| Step | User goal | Current friction | Evidence | Proposed change | Priority |
| --- | --- | --- | --- | --- | --- |
| Example | Add a fourth line item | Add button is below a growing list | Browser observation | Stable local toolbar | P1 |

Use:

- **P0:** correctness, inaccessible controls, data loss, false status, broken mobile or unusable
  performance;
- **P1:** workflow order, repeated-task effort, loading continuity, error recovery;
- **P2:** visual consistency and small polish after the workflow is sound.

### Step 3 — Produce a project-specific plan

For every recommendation, state:

- the observed problem;
- the playbook principle it follows;
- the exact components or routes affected;
- expected behavior on desktop and mobile;
- accessibility requirements;
- data/API implications;
- verification method;
- what will not change.

Separate confirmed facts from assumptions. Ask only when a missing choice would materially alter
the outcome or authorize a destructive/external action.

### Step 4 — Implement in reviewable slices

- Preserve unrelated behavior.
- Reuse the project's component and token system.
- Keep layout and DOM order aligned.
- Add focused tests for each interaction changed.
- Do not weaken valid tests to obtain a passing result.
- Avoid adding dependencies for behavior that native HTML/CSS or the existing stack can provide.

### Step 5 — Verify real experience

Do not stop at type-checking. Use a real browser to inspect:

- desktop and approximately 390 px mobile layouts;
- keyboard-only operation and focus order;
- touch target geometry;
- no horizontal page overflow;
- long labels and realistic data;
- loading-to-loaded continuity;
- error, empty, success, pending and permission states;
- reduced-motion behavior;
- chart keyboard/table evidence;
- print behavior where relevant;
- cold and warmed performance separately.

Report skipped or credential-blocked checks honestly.

---

## 20. Definition of done for UI/UX changes

### Workflow

- [ ] The primary task is first and receives the appropriate space.
- [ ] Supporting records/history do not obstruct repeated work.
- [ ] Repeated-item actions remain within easy reach.
- [ ] Visual order, DOM order and keyboard order match.

### Interaction

- [ ] Whole visible action surfaces are clickable.
- [ ] Leading/trailing icons use consistent geometry.
- [ ] Hover, focus, pressed, pending and disabled states are distinct.
- [ ] Every target is at least 44 × 44 px.

### Forms

- [ ] Every control has a visible programmatic label.
- [ ] Values and units are not clipped.
- [ ] Wide layout uses horizontal space productively.
- [ ] Narrow layout stacks without page overflow.
- [ ] Validation preserves user input and points to a recovery action.
- [ ] Human input is primary; derived implementation evidence is secondary.

### Loading and performance

- [ ] The skeleton matches destination structure at desktop and mobile widths.
- [ ] The persistent shell does not disappear unnecessarily.
- [ ] Loading UI invents no data.
- [ ] Reduced-motion is respected.
- [ ] Action feedback appears within the intended threshold.
- [ ] Cold and warm timings are measured rather than assumed.

### Feedback

- [ ] Empty, warning, error, pending and success states are semantically distinct.
- [ ] Errors explain what happened and what to do next.
- [ ] Partial failure leaves independent content usable.
- [ ] Business codes/names replace raw IDs where possible.
- [ ] Request IDs are labelled and secondary.

### Charts and evidence

- [ ] The chart's encoding matches the actual domain state.
- [ ] Timezone, units and scale are explicit.
- [ ] Overview and focused detail are available where needed.
- [ ] Status/phase differences are not colour-only.
- [ ] Exact table/text evidence is available.
- [ ] Empty, print and narrow-screen behavior are deliberate.

### Accessibility and quality

- [ ] Keyboard workflow and visible focus pass.
- [ ] Dialog focus and Escape behavior pass.
- [ ] Screen-reader labels/status announcements are concise.
- [ ] Formatting, lint, strict typing, unit tests and production build pass.
- [ ] A real browser check passes at desktop and mobile sizes.
- [ ] No result, latency improvement or behavior is claimed without evidence.

---

## 21. Copy-paste kickoff prompt for another AI

```text
You are improving the UI/UX of an existing application for the same owner who approved the attached
Product Design DNA and UI/UX Playbook.

Read the playbook in full before proposing or editing anything. Treat it as a record of the owner's
design heuristics, not as a request to clone the Human-Centric Scheduler or reuse its exact palette.

First audit the new project's users, main workflows, architecture, current components, design tokens,
loading/error/empty states, responsive behavior and accessibility. Identify concrete friction with
evidence from the current UI/code. Separate confirmed facts from assumptions.

Then produce a prioritized, project-specific plan. For each recommendation, name the observed
problem, the playbook principle it follows, the exact files/components affected, desktop/mobile and
keyboard behavior, data/API impact, verification method and what will remain unchanged.

Prioritize truth/correctness, task completion, accessibility, responsiveness and error recovery
before visual decoration. Put frequent tasks first, make whole visible action surfaces interactive,
avoid avoidable scrolling, keep controls readable in their actual containers, use human-friendly
inputs, match loading skeletons to final geometry and explain failures with a safe next action.

Preserve what already works. Do not weaken authorization, constraints, tests or data integrity for
visual convenience. Do not fabricate data, performance or success claims. Implement in reviewable
slices, run the project's quality gates, and verify the real browser experience at desktop and
approximately 390px mobile width, including keyboard focus, 44px targets, reduced motion, loading,
empty/error states and horizontal overflow.

Lead the final report with the outcome, files changed, checks run, measured evidence and remaining
limitations.
```

## 22. Portable adaptation worksheet

Complete this before applying the playbook to a different product:

```text
Product:
Primary user:
Secondary users/roles:
Most frequent task:
Highest-risk task:
Most repeated form/list interaction:
Most important evidence or chart:
Human time/quantity vocabulary:
Desktop usage context:
Mobile usage context:
Current visual identity worth preserving:
Current performance baseline:
Known accessibility gaps:
Current loading-state mismatch:
Current error/empty-state gaps:
Actions requiring confirmation/audit:
Project-specific constraints that override this playbook:
```

The resulting design should feel like it was made for that product while still carrying the owner's
core character: practical, professional, readable, evidence-led, responsive and respectful of the
user's effort.
