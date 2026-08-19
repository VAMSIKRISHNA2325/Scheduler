# Contributing

Read `AGENTS.md`, the nearest nested `AGENTS.md`, `.agent/PLANS.md`, `.agent/EXECPLAN.md` and the milestone-relevant specifications before editing.

Keep changes inside the approved ownership boundaries. Frontend code must not access operational Supabase tables or backend/database internals. Pure scheduling and simulation code must not import FastAPI, SQLAlchemy or Supabase clients.

Before handing off a change, run the checks relevant to its scope and record exact evidence in `.agent/EXECPLAN.md`. Never weaken a hard constraint or a meaningful test to obtain a green build.

