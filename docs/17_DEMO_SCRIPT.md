# 17 — Seven-Minute Demonstration Script

## Before the audience arrives

- Start/reset local Supabase, seed the deterministic factory and start FastAPI/Next.js.
- Confirm the admin, planner and viewer accounts can sign in without showing their passwords.
- Keep one accepted schedule available, but be ready to generate another from the UI.
- Use a desktop viewport and keep browser zoom readable. Do not depend on the hosted aliases until
  the M14 Supabase blocker is cleared.

## 0:00–0:40 — Problem and architecture

Show the login/title, then the planner dashboard.

Say: “This prototype combines machine and qualified-worker scheduling, human workload objectives,
disruption repair and stochastic execution. Supabase supplies Auth/PostgreSQL; the browser sends a
bearer token to one FastAPI business API. OR-Tools and SimPy run as pure in-process modules.”

## 0:40–1:35 — Trusted factory inputs

Open Machines, Workers and Products. Point out skills, availability, risk/capacity and a multi-step
routing. Open an order and its released snapshot.

Say: “Release freezes the routing used for scheduling. Calendar intervals are half-open, and every
operation must have a machine and qualified worker candidate before solving.”

## 1:35–2:15 — Safe import and roles

Open Imports and show preview/row validation. If time permits, switch briefly to viewer or show the
read-only state.

Say: “Preview does not mutate. Commit is atomic. Viewer restrictions are also enforced by FastAPI
using database membership, not by hidden buttons alone.”

## 2:15–3:35 — Schedule generation

Open Schedules → New. Select a small released set and run EDD, then balanced CP-SAT with a short time
limit. Show the explicit status and validation/provenance.

Say: “Both methods enforce the same hard constraints. CP-SAT changes objective weights; it never
silently relaxes feasibility. `FEASIBLE` is an accepted incumbent, not an optimality claim.”

## 3:35–4:35 — Explain the schedule

Open the result. Show machine and worker Gantts, then the accessible table, objective contribution,
workload/exposure and cost tabs. Compare the two runs and publish an accepted one.

Say: “Every bar has a table record. Overtime, workload, risk-exposure index, delivery and modelled
paise costs remain separate and traceable.”

## 4:35–5:50 — Dynamic recovery

Open Disruptions. Record a machine breakdown that intersects pending work, preview the affected set,
then compare local and full-future repair.

Say: “Completed work is immutable. The requested in-progress policy is preserved exactly. Local
infeasibility is reported rather than widened. The comparison retains both strategies and explains
every resource or start-time change.”

## 5:50–6:40 — Stochastic simulation

Run five triangular replications with a visible seed. Show planned-versus-simulated differences,
confidence intervals and table alternative. Reuse the seed.

Say: “SimPy evaluates the accepted assignment under stated assumptions. Student-t intervals describe
these replications only; this is not an industrial performance claim.”

## 6:40–7:00 — Audit and honest conclusion

Open Audit as admin and point out request IDs/provenance. End on the research/limitations page.

Say: “The full local stack, role isolation, solver validation and research pipeline are reproducible.
The Vercel applications build from their correct roots, but hosted Supabase Auth, pooler readiness and
production migration smoke remain explicitly blocked until project credentials and approval are
provided.”

## Questions to anticipate

- Why not always CP-SAT? Dispatching rules are fast, transparent baselines; bounded CP-SAT can produce
  a better objective incumbent but may not prove optimality.
- Is human exposure medical? No. It is a configurable scheduling index and must not be interpreted as
  diagnosis.
- Can the frontend read Supabase tables? No. It uses Supabase only for session handling; FastAPI owns
  operational access.
- Are the reported improvements real-factory improvements? No. They are synthetic experiment outputs
  under committed assumptions.
- Can a disruption overwrite history? No. Source snapshots and completed work are immutable; repair
  creates a new result.

