"""Resumable offline paired scheduling/simulation experiment runner."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from collections.abc import Mapping
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.enums import ScheduleAlgorithm, ScheduleStatus
from app.domain.models import Objective, SchedulingProblem, SimulationRequest
from app.research.models import ExperimentConfiguration, MethodDefinition
from app.research.scenarios import generate_scenario
from app.scheduling.baselines import schedule_baseline
from app.scheduling.baselines.engine import BASELINE_ALGORITHMS
from app.scheduling.optimization.solver import optimize_schedule
from app.scheduling.target_fixture import build_target_problem
from app.simulation.engine import run_simulation
from app.simulation.sampling import derive_seed

RESULT_FIELDS = (
    "experiment_id",
    "scenario_id",
    "method",
    "objective_mode",
    "repair_policy",
    "replication",
    "seed",
    "order_load",
    "due_tightness",
    "processing_cv",
    "breakdown_duration",
    "worker_availability",
    "solver_status",
    "solver_time_ms",
    "objective_value",
    "planned_makespan_minutes",
    "planned_total_tardiness_minutes",
    "planned_on_time_rate_bp",
    "planned_overtime_minutes",
    "planned_workload_range_bp",
    "planned_risk_exposure_excess",
    "planned_estimated_cost_paise",
    "makespan_minutes",
    "total_tardiness_minutes",
    "on_time_rate_bp",
    "overtime_minutes",
    "workload_range_bp",
    "risk_exposure_excess",
    "machine_changes",
    "worker_changes",
    "start_shift_minutes",
    "estimated_cost_paise",
    "simulation_runtime_ms",
    "service_version",
    "ortools_version",
    "simpy_version",
    "git_sha",
    "error_code",
    "error_message",
)
SOLVED = {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}


def _load_configuration(path: Path) -> ExperimentConfiguration:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ExperimentConfiguration.model_validate(document)


def _load_problem(path: Path) -> SchedulingProblem:
    document = json.loads(path.read_text(encoding="utf-8"))
    return SchedulingProblem.model_validate(document.get("problem", document))


def _resolve_problem(
    config_path: Path,
    reference: str,
    time_limit: int,
    search_workers: int = 1,
) -> tuple[str, SchedulingProblem]:
    if reference == "builtin://target":
        problem = build_target_problem(time_limit_seconds=time_limit)
        return reference, problem.model_copy(
            update={"solver": problem.solver.model_copy(update={"search_workers": search_workers})}
        )
    problem_path = (config_path.parent / reference).resolve()
    return reference, _load_problem(problem_path)


def _git_sha() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "UNAVAILABLE"


def _configuration_hash(configuration: ExperimentConfiguration) -> str:
    canonical = json.dumps(
        configuration.model_dump(mode="json", by_alias=True),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _read_existing(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _row_key(row: Mapping[str, Any]) -> tuple[str, str, int]:
    return str(row["scenario_id"]), str(row["method"]), int(row["replication"])


def _write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(rows, key=_row_key))
    temporary.replace(path)


def _build_schedule(
    problem: SchedulingProblem,
    method: MethodDefinition,
    time_limit: int,
    search_workers: int,
) -> Any:
    if method.algorithm in BASELINE_ALGORITHMS:
        return schedule_baseline(problem, method.algorithm)
    if method.algorithm != ScheduleAlgorithm.CP_SAT or method.objective_mode is None:
        raise ValueError(f"Unsupported experiment method algorithm: {method.algorithm.value}")
    optimized_problem = problem.model_copy(
        update={
            "algorithm": ScheduleAlgorithm.CP_SAT,
            "objective": Objective.model_validate({"mode": method.objective_mode}),
            "solver": problem.solver.model_copy(
                update={
                    "time_limit_seconds": time_limit,
                    "search_workers": search_workers,
                }
            ),
        }
    )
    return optimize_schedule(optimized_problem)


def _base_row(
    configuration: ExperimentConfiguration,
    scenario: Any,
    method: MethodDefinition,
    problem: SchedulingProblem,
    git_sha: str,
) -> dict[str, Any]:
    breakdown_duration = sum(
        (item.end_minute or item.start_minute) - item.start_minute
        for item in configuration.simulation.fixed_disruptions
        if item.type.value in {"MACHINE_BREAKDOWN", "PLANNED_MAINTENANCE"}
    )
    return {
        "experiment_id": configuration.experiment_id,
        "scenario_id": scenario.id,
        "method": method.name,
        "objective_mode": method.objective_mode.value if method.objective_mode else "",
        "repair_policy": "",
        "order_load": len(problem.orders),
        "due_tightness": scenario.due_tightness,
        "processing_cv": configuration.simulation.processing_cv_bp,
        "breakdown_duration": breakdown_duration,
        "worker_availability": scenario.worker_availability_bp,
        "machine_changes": 0,
        "worker_changes": 0,
        "start_shift_minutes": 0,
        "service_version": package_version("human-centric-scheduler-backend"),
        "ortools_version": package_version("ortools"),
        "simpy_version": package_version("simpy"),
        "git_sha": git_sha,
        "error_code": "",
        "error_message": "",
    }


def run(
    configuration: ExperimentConfiguration,
    config_path: Path,
    output: Path,
    *,
    resume: bool,
    force: bool,
    smoke: bool,
) -> int:
    if output.exists() and any(output.iterdir()) and not (resume or force):
        raise FileExistsError("Output directory exists; use --resume or --force explicitly.")
    output.mkdir(parents=True, exist_ok=True)
    results_path = output / "results.csv"
    rows: list[dict[str, Any]] = [] if force else _read_existing(results_path)
    completed_keys = {_row_key(row) for row in rows}
    problem_reference, base_problem = _resolve_problem(
        config_path,
        configuration.base_problem,
        configuration.solver_time_limit_seconds,
        configuration.solver_search_workers,
    )
    scenarios = configuration.scenarios[:1] if smoke else configuration.scenarios
    methods = configuration.methods[:2] if smoke else configuration.methods
    replications = 1 if smoke else configuration.simulation.replications
    git_sha = _git_sha()

    manifest: dict[str, Any] = {
        "schemaVersion": "1.0",
        "experimentId": configuration.experiment_id,
        "configurationSha256": _configuration_hash(configuration),
        "configuration": configuration.model_dump(mode="json", by_alias=True),
        "baseProblem": problem_reference,
        "baseProblemSha256": hashlib.sha256(
            json.dumps(
                base_problem.model_dump(mode="json", by_alias=True),
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest(),
        "gitSha": git_sha,
        "serviceVersion": package_version("human-centric-scheduler-backend"),
        "ortoolsVersion": package_version("ortools"),
        "simpyVersion": package_version("simpy"),
        "status": "RUNNING",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    for scenario_index, scenario in enumerate(scenarios):
        scenario_seed = derive_seed(configuration.base_seed, scenario_index, "scenario")
        problem = generate_scenario(base_problem, scenario, scenario_seed)
        simulation_seed = derive_seed(configuration.base_seed, scenario_index, "simulation")
        for method in methods:
            expected_keys = {
                (scenario.id, method.name, replication) for replication in range(replications)
            }
            if expected_keys.issubset(completed_keys):
                print(f"skip {scenario.id}/{method.name}: already complete", flush=True)
                continue
            base_row = _base_row(configuration, scenario, method, problem, git_sha)
            try:
                schedule = _build_schedule(
                    problem,
                    method,
                    configuration.solver_time_limit_seconds,
                    configuration.solver_search_workers,
                )
                solver_time = schedule.solver.wall_time_seconds * 1_000 if schedule.solver else 0
                objective_value = (
                    schedule.objective_provenance.total_weighted_objective
                    if schedule.objective_provenance
                    else ""
                )
                if schedule.status not in SOLVED:
                    for replication in range(replications):
                        key = (scenario.id, method.name, replication)
                        if key in completed_keys:
                            continue
                        rows.append(
                            {
                                **base_row,
                                "replication": replication,
                                "seed": derive_seed(simulation_seed, replication, "replication"),
                                "solver_status": schedule.status.value,
                                "solver_time_ms": round(solver_time, 3),
                                "objective_value": objective_value,
                                "error_code": "NO_ACCEPTED_SCHEDULE",
                                "error_message": "Method returned no accepted schedule.",
                            }
                        )
                        completed_keys.add(key)
                else:
                    simulation_configuration = configuration.simulation.model_copy(
                        update={
                            "replications": replications,
                            "base_seed": simulation_seed,
                        }
                    )
                    simulation = run_simulation(
                        SimulationRequest(
                            scenario_name=scenario.id,
                            problem=problem,
                            schedule=schedule,
                            configuration=simulation_configuration,
                        )
                    )
                    for replication_result in simulation.replications:
                        key = (scenario.id, method.name, replication_result.replication)
                        if key in completed_keys:
                            continue
                        metrics = replication_result.metrics
                        planned = schedule.metrics
                        rows.append(
                            {
                                **base_row,
                                "replication": replication_result.replication,
                                "seed": replication_result.seed,
                                "solver_status": schedule.status.value,
                                "solver_time_ms": round(solver_time, 3),
                                "objective_value": objective_value,
                                "planned_makespan_minutes": planned.makespan_minutes,
                                "planned_total_tardiness_minutes": (
                                    planned.total_tardiness_minutes
                                ),
                                "planned_on_time_rate_bp": planned.on_time_rate_bp,
                                "planned_overtime_minutes": (planned.total_exact_overtime_minutes),
                                "planned_workload_range_bp": planned.workload_range_bp,
                                "planned_risk_exposure_excess": (planned.total_exposure_excess),
                                "planned_estimated_cost_paise": (
                                    planned.total_estimated_cost_paise
                                ),
                                "makespan_minutes": metrics.makespan_minutes,
                                "total_tardiness_minutes": metrics.total_tardiness_minutes,
                                "on_time_rate_bp": metrics.on_time_rate_bp,
                                "overtime_minutes": metrics.total_exact_overtime_minutes,
                                "workload_range_bp": metrics.workload_range_bp,
                                "risk_exposure_excess": metrics.total_exposure_excess,
                                "estimated_cost_paise": metrics.total_estimated_cost_paise,
                                "simulation_runtime_ms": replication_result.runtime_milliseconds,
                            }
                        )
                        completed_keys.add(key)
            except Exception as exc:
                for replication in range(replications):
                    key = (scenario.id, method.name, replication)
                    if key in completed_keys:
                        continue
                    rows.append(
                        {
                            **base_row,
                            "replication": replication,
                            "seed": derive_seed(simulation_seed, replication, "replication"),
                            "solver_status": "FAILED",
                            "error_code": type(exc).__name__,
                            "error_message": str(exc)[:500],
                        }
                    )
                    completed_keys.add(key)
            _write_rows(results_path, rows)
            print(f"complete {scenario.id}/{method.name}", flush=True)

    manifest["status"] = "COMPLETE"
    manifest["rowCount"] = len(rows)
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(rows)} rows to {results_path}", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    configuration = _load_configuration(args.config.resolve())
    return run(
        configuration,
        args.config.resolve(),
        args.output.resolve(),
        resume=args.resume,
        force=args.force,
        smoke=args.smoke,
    )


if __name__ == "__main__":
    raise SystemExit(main())
