# Codex Execution-Plan Rules

This repository uses a living execution plan for work that spans several files, services or hours. The project-specific plan is `.agent/EXECPLAN.md`.

## Purpose

An execution plan must be sufficient for a new coding agent to continue the project using only the repository. It is not a static proposal. It is a continuously updated implementation record containing the intended design, completed work, current state, discoveries, decisions, evidence and next actions.

## Required behaviour

When implementing this project, the agent must:

1. read the entire current execution plan before substantial work;
2. inspect the repository and verify whether the plan still matches reality;
3. update the plan before implementation when a milestone needs clarification;
4. implement a demonstrable vertical slice rather than creating disconnected placeholders;
5. run the listed validation commands and record meaningful results;
6. update progress immediately after a milestone or important discovery;
7. keep the plan self-contained so another agent can resume without prior chat context;
8. continue to the next planned milestone without asking the user for routine next steps;
9. document any unavoidable deviation, why it was necessary and its effect on scope;
10. leave the repository in a runnable state at every stopping point.

## Mandatory sections of the project plan

The plan must retain these sections:

- project outcome;
- non-negotiable constraints;
- current repository state;
- progress checklist with timestamps or sequence numbers;
- architecture and data flow;
- milestone descriptions;
- exact acceptance criteria;
- validation commands;
- decisions and rationale;
- discoveries and risks;
- unresolved blockers;
- deployment status;
- final evidence and retrospective.

## Progress notation

Use the following states:

- `[ ]` not started;
- `[~]` in progress;
- `[x]` complete and verified;
- `[!]` blocked, with the blocker described immediately below it.

Do not mark an item complete merely because files exist. A complete item must satisfy its acceptance criteria and pass the relevant checks.

## Decision records

Every architecture or scope decision that differs from the original plan must include:

- the date or milestone;
- the decision;
- alternatives considered;
- reason for the decision;
- migration or compatibility effect;
- whether the user must be informed.

## Milestone completion evidence

For every completed milestone, record:

- important files added or changed;
- commands executed;
- test counts or a concise test summary;
- demonstration path;
- known limitations that remain for later milestones.

## Handling ambiguity

Resolve ordinary implementation details autonomously by following the product documents and simplest maintainable design. Do not ask the user to choose libraries, folder names, colours or test frameworks already specified. Ask only when:

- a destructive action affects user data;
- production credentials or external account approval are required;
- two requirements directly conflict and neither has priority;
- completing the request would require expanding scope beyond the stated major-project boundary.

If credentials are missing, implement all code, provide `.env.example`, use local/test substitutes and record the deployment checkpoint as blocked rather than stopping the whole project.

## Prototyping difficult parts

Before building dependent UI or persistence, create small executable proofs for:

- OR-Tools optional intervals with machine-worker assignment;
- calendar blocking;
- human-centric objective scaling;
- local repair with frozen operations;
- deployment of OR-Tools in a Vercel Python function.

Retain useful prototypes as tests or documented examples. Remove throwaway code after the production implementation is verified.

## Validation discipline

The agent must never make tests pass by:

- weakening or deleting assertions without justification;
- skipping failing tests;
- returning hard-coded schedules or KPIs;
- swallowing solver errors;
- changing a hard domain constraint into a soft one;
- accepting an invalid solver response;
- marking external deployment complete without a reachable health check.

## Plan finalization

At project completion, update the plan with:

- all milestones marked and evidenced;
- production and preview deployment URLs as placeholders or actual values;
- exact setup commands from a clean clone;
- demo credentials procedure, not a committed password;
- known academic limitations;
- recommended future work;
- a concise final retrospective comparing intended and delivered scope.
