"""Run a bounded, reproducible solver smoke; output is evidence, not a claimed result."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.enums import ScheduleStatus
from app.scheduling.optimization import optimize_schedule
from app.scheduling.target_fixture import build_target_problem

CONTROLLED_STATUSES = {
    ScheduleStatus.OPTIMAL,
    ScheduleStatus.FEASIBLE,
    ScheduleStatus.INFEASIBLE,
    ScheduleStatus.TIME_LIMIT_NO_SOLUTION,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", choices=("target",), default="target")
    parser.add_argument("--time-limit", type=int, default=20, choices=range(1, 51))
    args = parser.parse_args()
    problem = build_target_problem(time_limit_seconds=args.time_limit)
    started = time.perf_counter()
    result = optimize_schedule(problem)
    elapsed = time.perf_counter() - started
    solver = result.solver
    payload = {
        "fixture": args.fixture,
        "status": result.status.value,
        "operationCount": sum(len(order.operations) for order in problem.orders),
        "candidateCount": solver.candidate_count if solver else None,
        "solverWallTimeSeconds": round(solver.wall_time_seconds, 6) if solver else None,
        "processElapsedSeconds": round(elapsed, 6),
        "objectiveValue": solver.objective_value if solver else None,
        "bestObjectiveBound": solver.best_objective_bound if solver else None,
        "relativeGap": solver.relative_gap if solver else None,
        "engineVersion": solver.engine_version if solver else None,
        "timeLimitSeconds": args.time_limit,
    }
    print(json.dumps(payload, sort_keys=True))
    if result.status not in CONTROLLED_STATUSES:
        return 1
    if elapsed > args.time_limit + 10:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
