# Frontend

Next.js App Router frontend with Supabase SSR authentication. Supabase is used only for identity/session operations; every operational request goes through the typed FastAPI client in `src/lib/api`.

```powershell
corepack enable
pnpm install --frozen-lockfile
Copy-Item .env.example .env.local
pnpm dev
```

Quality gates:

```powershell
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
pnpm build
pnpm test:e2e
```

The Vercel project is `human-centric-scheduler-frontend` with Git root directory `frontend`.
Configure only `NEXT_PUBLIC_*` Supabase identity values and the FastAPI base URL in this project;
database URLs and server-side Supabase secrets belong exclusively to the backend project.
