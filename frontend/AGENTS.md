# frontend/AGENTS.md — Frontend Instructions

## Scope

Everything under `frontend/` is browser-facing or Next.js server-rendering code. Keep all backend, database, optimisation, simulation and research logic out of this folder.

## Required stack and layout

- Next.js App Router;
- React;
- strict TypeScript;
- accessible component primitives;
- Tailwind or the selected design-token system;
- React Hook Form and Zod for forms;
- Plotly or another approved chart library loaded dynamically where needed;
- Vitest/Testing Library and Playwright;
- Supabase clients created with `@supabase/ssr`;
- generated API types under `frontend/src/lib/api/generated/`.

Use one `package.json`, one lockfile and one frontend test/build configuration in this folder.

## Authentication

- Use the Supabase publishable key only.
- Create separate browser and server clients with cookie-aware SSR handling.
- Protect pages with verified claims/current-user checks according to the current Supabase SSR guidance.
- Use the session only to obtain the access token forwarded to FastAPI; never trust the embedded user or metadata for application authorization.
- Implement sign-in, sign-out, callback, access-pending, forgot-password and reset-password states as required by the product specification.
- Never expose `SUPABASE_SECRET_KEY`, `DATABASE_URL`, database passwords or Auth Admin credentials.

## API boundary

- All operational data comes from the FastAPI backend.
- Do not call `supabase.from(...)`, RPC or the Data API for machines, workers, products, orders, schedules, disruptions, simulations, audit or memberships.
- Centralize HTTP behavior in one typed client:
  - attach `Authorization: Bearer <access-token>`;
  - attach/echo `X-Request-ID`;
  - attach `Idempotency-Key` to selected mutations;
  - parse the standard error envelope;
  - refresh an expired session at most once;
  - retry mutations only when idempotency makes the retry safe;
  - enforce bounded client timeouts above the configured backend solver limit.
- Do not manually duplicate Pydantic contracts. Generate types from committed backend OpenAPI and add runtime schemas for critical schedule payloads.

## UI rules

Every screen must include deliberate:

- loading;
- empty;
- validation;
- forbidden;
- not-found;
- timeout;
- dependency-unavailable;
- unexpected-error states.

Charts must have accessible table or textual alternatives. Gantt bars need keyboard focus and meaningful labels. Status is never communicated by colour alone.

Do not label a run `optimal` unless the backend status is `OPTIMAL`. Do not invent savings, impact percentages or live factory data.

## Testing

Test:

- authentication redirects and session refresh;
- role-aware navigation;
- API token/header behavior;
- form validation and server error mapping;
- loading/empty/error/forbidden states;
- machine and worker Gantt accessible alternatives;
- schedule comparison;
- disruption workflow;
- simulation workflow;
- no secret/database value in client output;
- no direct operational Supabase table access.

Run lint, typecheck, unit tests, production build and relevant Playwright specs before completion.
