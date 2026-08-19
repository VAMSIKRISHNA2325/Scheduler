# Handoff: App-wide UX hardening (error/empty states + business codes)

Written 2026-08-13 for a fresh coding agent (Codex) picking this up cold. Phase 1 is done, deployed,
and verified on production. Phases 2-6 are fully planned but **not started** — zero frontend files
have been touched.

The full approved plan (identical content, kept here so it survives outside Claude Code's local plan
storage) is reproduced in full below under "The approved plan". Read the whole thing before touching
code — it names exact files, exact function signatures, and several non-obvious gotchas that were
independently verified against this codebase (not assumed).

## Why this work exists

An MSME factory admin using the live app hit two problems:

1. **Raw UUIDs instead of business codes.** Schedule validation warned
   `Order 67ca5096-c40f-400c-8030-884eedc69fc7 is due after the planning horizon` — unreadable. The
   UUID was baked into the backend message even though `order.code` (e.g. `ORD-1001`) was available on
   the same line.
2. **Failures that explain nothing.** A full-page *"The planning workspace could not be displayed."*
   with zero cause, and separately *"The backend is unavailable."* which was actually a **CORS
   rejection while the backend was healthy** — the app asserted something false to the user.

Both are now understood precisely (see "Root causes" in the plan below) and Phase 1 (the backend half
of bug #1) is fixed, tested, and live.

## What's done (Phase 1) — do not redo this

`backend/app/scheduling/validation.py` and `backend/app/scheduling/result_validation.py` were rewritten
so every diagnostic/result-check message uses business codes (`ORD-1001`, `ORD-1001/OP10`) instead of
raw UUIDs, with the existing `*Id` detail keys preserved and new sibling `*Code` keys added only when
they resolve. Three-ish genuinely-unresolvable reference sites (unknown machine/previous-assignment/
disruption references) intentionally keep `id <uuid>` wording — that IS the error being reported, there
is no code to show.

Concretely: `_operation_ref(order, operation) -> "ORD-1001/OP10"` helper added to `validation.py`; a
`_Names` label-resolver dataclass added to `result_validation.py`, built once per validation call from
the live `problem`, with `.machine()/.operation()/.worker()` methods that fall back to `f"id {x}"` when
unresolvable. `ResultIssue.operation_id` and `ProblemDiagnostic.details["*Id"]` were deliberately left
as raw UUIDs throughout — only human-facing `.message` strings and new `*Code` detail keys changed.

4 new tests added to `backend/tests/test_scheduling_validation.py` (the `DUE_AFTER_HORIZON` fix itself,
order-without-operations, operation-without-machine-option, unresolvable-reference-still-shows-id), one
extended in `test_result_validation.py`. All verified to actually exercise the new behavior (built
against `tests/helpers.py::minimal_problem_payload()`'s known codes `O-01`/`CUT`, not tautological).

**Verified and deployed:** `ruff check`, `ruff format --check`, `mypy app tests scripts`, `pytest -q`
(197 passed, was 193), `python scripts/verify_repository_boundaries.py`, `python
scripts/export_openapi.py --check` (message content isn't part of the JSON Schema, so this was a
no-op — confirmed), and `pnpm api:check` on the frontend (zero generated-type drift, so **no frontend
change was forced by Phase 1**). Deployed backend-only: `dpl_EWUZE1ywJuHMHAT2jpXbwbXtfivM`, READY,
aliased to `https://human-centric-scheduler-backend.vercel.app`; `/api/v1/health/ready` confirmed
`200`/`database: available` after deploy. Full narrative in `.agent/EXECPLAN.md` under "App-wide UX
hardening: error/empty states + business codes in diagnostics".

## What's left (Phases 2-6) — this is the actual task

Everything in the plan below except Phase 1. In short: a pure isomorphic failure-description layer
(`src/lib/api/failure.ts`), a truthfulness fix to `src/lib/api/client.ts` (stop asserting the backend is
down on CORS/network failures), a `src/lib/page-data.ts` helper so Server Components can catch and
explain their own failures inline, four small shared React components in `src/components/feedback/`,
fixing `(app)/layout.tsx` (the actual root cause of the opaque full-page error — it calls
`getAppContext()` directly, so any auth/API failure there escapes to the global boundary before any
page body runs), wiring inline error states into every fetch-bearing page, then a mechanical sweep
adopting the new shared components everywhere and fixing several already-identified bugs (the calendar
form shows failures in green success styling; a few tables render a stranded header row with no empty
state).

## How to work in this repo (established conventions — follow these)

- **No git.** This is not a git repository. Do not run git commands. Other tooling/sessions may be
  editing the same files concurrently — re-read a file immediately before editing it, don't trust a
  stale view from earlier in your own session.
- **Backend checks** (run from `backend/`, with the project venv active — `python -m pytest`, not bare
  `pytest`): `python -m ruff check app tests scripts`, `python -m ruff format --check app tests
  scripts`, `python -m mypy app tests scripts`, `python -m pytest -q`. All must be clean before
  deploying. (`mypy` has occasionally hit a transient
  `ImportError: DLL load failed while importing internal: An Application Control policy has blocked
  this file` on first run, unrelated to code changes — just retry once.)
- **Frontend checks** (run from `frontend/`): `npx pnpm@11.21.0 test`, `npx pnpm@11.21.0 lint`, `npx
  pnpm@11.21.0 typecheck`, `npx pnpm@11.21.0 format:check`, and after any backend-touching change
  `npx pnpm@11.21.0 api:check`. Build check before deploying: `npx pnpm@11.21.0 build` (needs public env
  vars — see below).
- **Repo boundary check** (from repo root): `python scripts/verify_repository_boundaries.py`.
- **Deploying.** Both `human-centric-scheduler-frontend` and `human-centric-scheduler-backend` are
  separate Vercel projects, each with **Root Directory set to `frontend`/`backend`** in project
  settings. The safe pattern, used repeatedly:
  1. Create `.agent/deploy-staging-<name>-<timestamp>/` (PowerShell).
  2. `robocopy` the app source into a **nested** `frontend/` (or `backend/`) subfolder under that
     staging root — excluding `node_modules`, `.next`, `.vercel`, `__pycache__`, `.venv`,
     `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, coverage/test-result artifacts, and all `.env*`
     except `.env.example`.
  3. Copy `frontend/.vercel/project.json` (or `backend/...`) to the **staging root's** `.vercel/
     project.json` — NOT into the nested subfolder. (Getting this backwards produces `The specified
     Root Directory "frontend" does not exist.`)
  4. `cd` to the **staging root** (not the nested subfolder) and run `npx vercel@58.9.0 deploy --prod
     --yes`.
  5. A transient `"Not authorized"` on the very first attempt can just be retried once, no other change
     needed.
  6. Clean up the staging directory afterward. If removal fails with "Device or resource busy" /
     "in use", it's almost always Windows not having released the just-exited Vercel CLI process's file
     handles yet — a plain, immediate retry of the same removal command (no sleep needed) succeeds.
  7. After deploying, always independently verify: `curl
     https://human-centric-scheduler-backend.vercel.app/api/v1/health/ready` (expect
     `{"data":{"status":"ready","database":"available"}}`), and for backend changes, pull real runtime
     logs (`npx vercel@58.9.0 logs human-centric-scheduler-backend.vercel.app -n 100`) rather than
     assuming a deploy succeeding means the code path actually works.
  8. Frontend build needs public env vars if building locally to sanity-check before deploy — safe
     localhost dev defaults are in `frontend/.env.example` and are sufficient for a build-only check
     (no real secrets needed for `next build` to succeed).
- **Do not deploy frontend and backend together** — deploy each independently per phase so a bad phase
  is easy to isolate and roll back.
- **Update `.agent/EXECPLAN.md`** (append, never rewrite/truncate existing content) with a section per
  phase completed, following the style already in that file — what changed, why, and how it was
  verified. This file is the project's running record and other sessions rely on it.

---

## The approved plan

*(Reproduced verbatim from `C:\Users\mrvam\.claude\plans\when-i-shift-from-starry-steele.md` as
approved by the user. Phase 1 within it is now complete — see above for exactly what shipped. Phases
2-6 are the remaining work, unchanged from what's written here.)*

# Error, empty & identity states — app-wide UX hardening

### Context

Two failures hit on the live app by an MSME factory admin:

1. **Raw UUIDs instead of business codes.** Schedule validation warns `Order
   67ca5096-c40f-400c-8030-884eedc69fc7 is due after the planning horizon` — unreadable. The UUID is
   baked into the **backend** message at `validation.py:309`, even though `order.code` (`ORD-1001`) is
   available on the same line. *(Fixed in Phase 1.)*
2. **Failures that explain nothing.** A full-page *"The planning workspace could not be displayed."*
   with no cause, and separately *"The backend is unavailable."* which was actually a **CORS rejection
   while the backend was healthy** — the app asserted something false.

Root causes, all verified in code:

- `frontend/src/lib/api/client.ts:66` turns **every** non-ApiError into `BACKEND_UNAVAILABLE /
  "The backend is unavailable."`. A browser fetch failure (offline, DNS, TLS, mixed content, **CORS**)
  is a `TypeError` and lands here. The app cannot know the backend is down, and must stop claiming it.
- **`frontend/src/app/(app)/layout.tsx:5` calls `await getAppContext()`.** When `auth/me` fails the
  *layout* throws before any page body runs, so the failure always escapes to the global boundary.
  **This is the actual source of the opaque screen, and it means per-page error states alone would
  never fire for the most common failure.**
- Next.js **sanitises Server Component errors in production** — `error.message` is replaced and
  `ApiError.code`/`requestId` are stripped; only `digest` survives. So `error.tsx` structurally
  *cannot* explain anything. Failures must be caught server-side, where the real error still exists,
  and crossed to the client as plain data.
- Duplication has let quality drift: `calendar-form.tsx` renders **failures in green success styling**
  with `role="status"` (silent to screen readers) — the one form of eight that lost its error branch,
  because the status block is copy-pasted 8 times with no shared component.

Outcome: every failure states what went wrong, why, and what to do next, in business language, with
the code/request-ID kept secondary for support. Every empty list says so. No raw UUID reaches a user.

**Scope confirmed with user:** full app-wide audit · inline per-page error states · plain language with
hidden technical detail.

---

### Phase 1 — Backend: business codes in diagnostics — ✅ DONE, see summary above

---

### Phase 2 — Pure lib layer (no UI)

**`src/lib/api/diagnostics.ts`** (new) — move `asRecord`/`displayDiagnostic` out of `schedule-model.ts`
(re-export from there so no import site changes). Add:
- `extractDiagnostics(error)` — the single implementation replacing the byte-identical `diagnosticList`
  (`schedule-wizard.tsx:140`) and `apiDiagnostics` (`recovery-console.tsx:70`).
- `humaniseIdentifiers(text, lookup)` — maps a known UUID to its code, truncates an unknown one to
  `67ca5096…`. Defence-in-depth against a stale backend.
- `displayDiagnostic` prefers `details.orderCode ?? operationCode ?? machineCode ?? workerCode`.

**`src/lib/api/failure.ts`** (new) — **pure and isomorphic**: imports only `./errors` and
`./diagnostics`. No `"use client"`, no `next/*`, no React. That is what lets one description layer
serve both server and client.

```ts
export interface FailureDescription {
  action: string; code: string; diagnostics: string[];
  explanation: string; requestId?: string; retryable: boolean;
  status?: number; title: string;
}
export function describeFailure(error: unknown, context?: { subject?: string }): FailureDescription;
export function toFormStatus(error: unknown, subject: string): FormStatusValue;
```

Code→copy table covering `NETWORK_REQUEST_FAILED`, `REQUEST_TIMEOUT`, `DEPENDENCY_UNAVAILABLE`,
`SESSION_EXPIRED`/`UNAUTHORIZED`, `FORBIDDEN`, `UNEXPECTED_API_RESPONSE`, `VALIDATION_ERROR`,
`SCHEDULE_INPUT_INVALID`, `SCHEDULE_INPUT_NOT_FOUND`, `VERSION_CONFLICT`, `DUPLICATE_CODE`,
`ORDER_ALREADY_RELEASED`, `NO_QUALIFIED_WORKER`, `INVALID_ROUTING`, `DOWNLOAD_FAILED`, `NOT_FOUND`,
`INTERNAL_ERROR`, unknown-code default (uses the backend's own message), and non-ApiError. Each entry
is cause + next step in factory language, e.g. `NO_QUALIFIED_WORKER` → *"No active worker holds every
skill this operation requires at the required level."* / *"Add the missing skill in Master data →
Workers, or lower the required level on the routing."* Keep the literal phrase **"already exists"** in
`DUPLICATE_CODE` copy so `workflow-forms.test.tsx:87` keeps passing.

**`src/lib/api/client.ts`** — three fixes:
- **Honest catch-all.** Delete `BACKEND_UNAVAILABLE` (verified: referenced nowhere but its own creation
  site). `TypeError` → `NETWORK_REQUEST_FAILED` *"The browser could not reach the scheduling
  service"* — with a comment recording that CORS is indistinguishable client-side and the backend was
  healthy during the real incident. Other → `UNEXPECTED_CLIENT_ERROR`. Status `0` (no response
  received); safe, as the only status branches are `!== 401` and four `=== 404`.
- **`options.signal` bug (l.39):** a caller-supplied signal currently disables the internal timeout.
  Use `AbortSignal.any([options.signal, timeoutController.signal])`; distinguish `REQUEST_TIMEOUT` from
  `REQUEST_CANCELLED` by which signal aborted. *Verify `AbortSignal.any` under jsdom 30 first;* fallback
  is an `addEventListener("abort", …, { once: true })` bridge.
- **`apiRequestValidated` (l.72):** `schema.parse` sits outside the try, so a `ZodError` escapes as a
  non-ApiError. Use `safeParse` → `UNEXPECTED_API_RESPONSE`. Prophylactic — zero call sites today.

**`src/lib/page-data.ts`** (new):

```ts
export async function loadPageData<T>(
  load: () => Promise<T>,
  options: { notFoundOn404?: boolean; subject?: string } = {},
): Promise<{ data: T; ok: true } | { failure: FailureDescription; ok: false }> {
  try { return { data: await load(), ok: true }; }
  catch (error) {
    unstable_rethrow(error);            // MUST be first — see below
    if (options.notFoundOn404 && error instanceof ApiError && error.status === 404) notFound();
    return { failure: describeFailure(error, { subject: options.subject }), ok: false };
  }
}
```

`unstable_rethrow` is **confirmed exported by Next 16.3** (`navigation.d.ts:128`) — no digest-string
hand-rolling. It must be the first statement in the catch: `getAppContext()` calls `redirect()`, and
swallowing that would show a fake error page to signed-out users instead of the login screen.

### Phase 3 — Feedback components + the two known bugs

New `src/components/feedback/`, all reusing **existing** CSS — no new design language:

| Component | Renders | Notes |
|---|---|---|
| `EmptyState` | `.empty-table` (+`.compact-empty`/`.panel`) | Byte-identical markup to today's 14 hand-written blocks → zero visual change. No ARIA role; an empty list is not an error. |
| `FormStatus` | `.form-status` / `.form-status-error` | `role={error ? "alert" : "status"}`. Adds secondary `<small>` with code + request ID. `className` prop preserves `calendar-form-status`. |
| `DiagnosticPanel` | `.error-panel` / `.warning-panel` | `title` prop replaces three hardcoded headings. Returns `null` when empty. |
| `PageErrorState` | `.centered-state` (page) / `.status-guidance` (panel) | `"use client"` for `router.refresh()` Retry, wrapped in `useTransition`. `.status-guidance`'s 2-col grid already reserves the right column for a CTA. |

Only CSS addition: `.form-status-meta { display:block; margin-top:6px; opacity:.72; font-size:.72rem; }`.

Then fix the two known bugs:
1. **`calendar-form.tsx:88-92,179-183`** — failures shown in green with `role="status"` and a bare UUID
   appended. Switch state to `FormStatusValue`, catch → `toFormStatus(...)`, render `<FormStatus
   className="calendar-form-status" …/>`. Fixes miscolouring, silence to screen readers, and the
   dangling UUID at once.
2. **`schedule-detail.tsx:266-321`** — Operations tab renders 7 `<th>` over an empty `<tbody>` for an
   INFEASIBLE run. Add an `EmptyState` branch pointing at the Warnings tab, and suppress the misleading
   `0 operations` chip in that branch.

### Phase 4 — Inline error states

**`(app)/layout.tsx` first — it gates everything else.** Wrap `getAppContext()` in `loadPageData`; on
failure render a bare `.centered-state` `PageErrorState` plus a sign-out escape (chrome is unavailable
without `context`). `getAppContext` is `cache()`d, so a page re-wrapping it reuses the memoised
rejection with no second call.

Then each fetch-bearing `(app)` page gains ~4 lines. Representative — `orders/page.tsx`:

```tsx
const result = await loadPageData(
  () => Promise.all([getFactoryResources(context, "orders"), getFactoryResources(context, "products")]),
  { subject: "Production orders" },
);
if (!result.ok) return <main className="planner-page" id="main-content">
  <PageErrorState failure={result.failure} variant="page" /></main>;
const [orders, products] = result.data;
```

`getAppContext()` stays outside the wrapper on pages (layout covers it; its `redirect()`s stay raw).
Detail pages (`schedules/[runId]`, `[runId]/disrupt`, `orders/[orderId]`, `products/[productId]`) swap
their hand-written 404 try/catch for `{ notFoundOn404: true }` — identical 404 behaviour, but non-404s
now explain themselves inline. `master-data/calendars` fans out one request per calendar → wrap that
`Promise.all` separately and use `variant="panel"` so one failure degrades one panel. `settings`/
`imports` do no extra fetch — skip.

`app/error.tsx` stays as last-resort but gets honest copy + the digest, **plus a comment recording why
it cannot show more** (Next.js sanitisation) so nobody "fixes" it back. `not-found.tsx:11` → `/dashboard`
(currently points at `/diagnostic`, a debug page).

### Phase 5 — Mechanical sweep

- `EmptyState` × 14 existing sites; `FormStatus` × 7 remaining forms (drop `skill-form`'s bespoke
  `DUPLICATE_CODE` branch — `describeFailure` owns it now); `DiagnosticPanel` × 4.
- **6 missing/stranded empty states:** `audit/page.tsx` and `disruptions/page.tsx` render `<table>`
  unconditionally with the empty message as a *sibling* → stranded header row; make them exclusive
  branches. Plus `calendar-exception-manager.tsx:195`, `recovery-console.tsx:531`, and two silent
  `null` renders (`simulation-workspace.tsx:507`, `recovery-console.tsx:308`). Note
  `recovery-console.tsx:319` shows *"No operation crosses this exact minute"* in a **green success
  box** — the same miscolouring class as the calendar bug.
- **`buildScheduleLabels()`** in `schedule-model.ts` kills the 3-way duplicated label maps
  (`schedules/[runId]`, `compare`, `[runId]/disrupt`) and their inconsistent `/` vs `·` separators —
  standardise on `·` (dominant app-wide). Use a structural `LabelledResource` type:
  **`schedule-model.ts` must never import `@/lib/app-context`**, which would pull `next/navigation` +
  `supabase/server` into the client bundle.
- **Wizard UUID mapping:** `schedules/new/page.tsx:13` filters to RELEASED, but the unfiltered `items`
  is already in memory — pass `orderLabels` at zero request cost and pipe diagnostics through
  `humaniseIdentifiers`. Do **not** add machine/worker fetches for this; Phase 1 fixes those at source
  and the 8-char truncation covers the rest.

### Phase 6 — Recovery/simulation diagnostics (deferred)

`simulation/engine.py:72`, `recovery/classification.py:67,197`, `recovery/transform.py:43,123,145`.
Touches `_interruption`'s signature and is covered by `test_rescheduling.py`/`test_simulation.py`;
least user-visible value, so land it last.

---

### Critical files

- `backend/app/scheduling/validation.py` — the reported bug (l.309) — ✅ done
- `frontend/src/app/(app)/layout.tsx` — the real blocker for every page failure
- `frontend/src/lib/api/client.ts` — the untruthful catch-all
- `frontend/src/lib/api/failure.ts`, `src/lib/page-data.ts`, `src/components/feedback/*` — new
- `frontend/src/components/master-data/calendar-form.tsx` — errors styled as success

### Verification

**Per phase:** backend `python -m pytest -q` + `ruff check` + `ruff format --check` + `mypy app tests
scripts`; frontend `pnpm test` + `pnpm typecheck` + `pnpm lint` + `pnpm format:check`; `python
scripts/verify_repository_boundaries.py`. Run `pnpm api:check` after any backend-touching change.

**New tests:**
- `failure.test.ts` — table-driven over every code; assert `NETWORK_REQUEST_FAILED` copy contains no
  "backend is unavailable"/"down"; non-ApiError inputs (`string`, `null`, `TypeError`) return
  `UNEXPECTED_ERROR` without throwing.
- `client.test.ts` — `TypeError` → `NETWORK_REQUEST_FAILED`; timeout → `REQUEST_TIMEOUT`; caller signal
  → `REQUEST_CANCELLED` **and** internal timeout still fires (the l.39 regression).
- `page-data.test.ts` — **`redirect()` and `notFound()` must reject, not resolve to `{ok:false}`.**
  Must land and stay green before Phase 4 starts.
- `feedback.test.tsx` — `FormStatus` error → `role="alert"` + `form-status-error`; success →
  `role="status"` without it. Add a **`CalendarForm` failure-path test** — the current suite only
  exercises its validation, never its failure branch, which is exactly how the bug shipped.

**Expected updates:** `workflow-forms.test.tsx:63-88` (asserts "already exists" — preserved by design,
verify), `schedule-workflows.test.tsx:134-223`, `recovery-simulation.test.tsx:375`.

**End-to-end:** point `NEXT_PUBLIC_API_BASE_URL` at a dead port and confirm pages explain the network
failure inline instead of the generic boundary. Then on production, re-run Create-a-schedule and
confirm warnings read `Order ORD-1001 …` (already true after Phase 1 — just re-confirm nothing
regressed). Run `pnpm test:e2e` (axe) after Phase 3 — the calendar form now exposes `role="alert"` on
failure.

### Risks

- **Swallowing `redirect()`** is the one severe failure mode — signed-out users would see a fake error
  instead of login. Mitigated by `unstable_rethrow` being first in the catch, and by the Phase-2 test
  gating Phase 4.
- `AbortSignal.any` under jsdom 30 — verify before committing; fallback documented.
- Deliberate visual change: `/` → `·` separator on two schedule pages. Note in `CHANGELOG.md` if one
  exists in this repo (check first).
- Guard rails worth adding: an ESLint `no-restricted-imports` on `src/lib/api/**` forbidding
  `next/navigation` and `@/lib/supabase/*`, so `failure.ts` stays isomorphic.
- Deploy backend and frontend **separately** per phase, using the established clean-staging pattern;
  update `.agent/EXECPLAN.md` as each phase lands.
