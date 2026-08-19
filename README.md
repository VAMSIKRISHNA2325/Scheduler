# Human-Centric Production Scheduler

Working prototype for **Integrated Human-Centric Production Scheduling and Dynamic Disruption Recovery Under Stochastic Shop-Floor Conditions**.

The repository has exactly two deployable application roots:

- `frontend/` — Next.js, React, Supabase SSR authentication and the planner interface;
- `backend/` — FastAPI, SQLAlchemy, Supabase migrations, OR-Tools, SimPy and research tooling.

FastAPI is the only operational API. The browser uses Supabase only for authentication and sends its access token to FastAPI as a bearer token.

## Local prerequisites

- Node.js 24 LTS and pnpm 11;
- Python 3.12 or newer compatible interpreter;
- Docker-compatible runtime;
- Supabase CLI;
- Vercel CLI only for deployment smoke tests.

## Quick start

Backend:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
supabase start
supabase db reset
uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
corepack enable
pnpm install --frozen-lockfile
Copy-Item .env.example .env.local
pnpm dev
```

Run `python scripts/verify_repository_boundaries.py` from the repository root before submitting changes. Detailed architecture, setup and milestone evidence live under `docs/` and `.agent/EXECPLAN.md`.

## Guides and final evidence

- [User guide](docs/16_USER_GUIDE.md)
- [Seven-minute demonstration](docs/17_DEMO_SCRIPT.md)
- [Generated research results and limitations](docs/15_RESEARCH_RESULTS.md)
- [Vercel deployment and hosted Supabase release gate](docs/14_DEPLOYMENT_RECORD.md)
- [Final acceptance and handoff](docs/18_FINAL_ACCEPTANCE.md)

Selected reproducible experiment rows, statistical tables and script-generated SVG figures are
under `backend/research/results/final/`. Their `analysis/analysis_manifest.json` records SHA-256
digests for every input/output. These are synthetic model outputs, not claimed factory improvements.

## Deployment roots

Create two Vercel projects from the same Git repository:

| Vercel project | Root directory |
| --- | --- |
| `human-centric-scheduler-frontend` | `frontend` |
| `human-centric-scheduler-backend` | `backend` |

Apply database migrations with the Supabase CLI from `backend/`; the API never runs migrations at startup.
Set hosted Supabase and backend environment variables separately in each Vercel project; never copy
local CLI keys into a hosted environment. The backend function limit is 50 seconds, matching the
hard solver limit, and the frontend is configured for Node.js 24.x.

Both production aliases build from source at their correct roots. They intentionally fail closed for
database/Auth-dependent traffic until hosted Supabase values and migration approval are supplied; do
not substitute fake credentials or describe liveness alone as production readiness.
