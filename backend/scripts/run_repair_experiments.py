"""Run deterministic local-versus-full disruption-recovery experiments."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.enums import DisruptionType, RepairMode, ScheduleAlgorithm, ScheduleStatus
from app.domain.models import (
    PreviousAssignment,
    PreviousSchedule,
    RecoverySettings,
    ReschedulingRequest,
)
from app.research.models import RepairExperimentConfiguration
from app.scheduling.baselines import schedule_baseline
from app.scheduling.recovery import compare_repair_strategies
from app.scheduling.target_fixture import build_target_problem

FIELDS = (
    "experiment_id",
    "scenario_id",
    "disruption_type",
    "repair_policy",
    "source_order_load",
    "recovery_order_load",
    "solver_status",
    "solver_time_ms",
    "recommended_policy",
    "comparable_objective",
    "makespan_minutes",
    "total_tardiness_minutes",
    "on_time_rate_bp",
    "overtime_minutes",
    "workload_range_bp",
    "risk_exposure_excess",
    "changed_operations",
    "machine_changes",
    "worker_changes",
    "start_shift_minutes",
    "unaffected_changes",
    "service_version",
    "ortools_version",
    "git_sha",
    "error_code",
    "error_message",
)
ACCEPTED = {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}


def _load_configuration(path: Path) -> RepairExperimentConfiguration:
    return RepairExperimentConfiguration.model_validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))
    )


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


def _hash_json(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _previous_schedule(assignments: tuple[Any, ...], scenario_id: str) -> PreviousSchedule:
    return PreviousSchedule(
        schedule_run_id=f"research-source-{scenario_id}",
        assignments=tuple(
            PreviousAssignment(
                operation_id=item.operation_id,
                machine_id=item.machine_id,
                worker_id=item.worker_id,
                start=item.start,
                end=item.end,
                setup_minutes=item.setup_minutes,
                processing_minutes=item.processing_minutes,
            )
            for item in assignments
        ),
    )


def _result_row(
    configuration: RepairExperimentConfiguration,
    scenario: Any,
    recovery_order_load: int,
    comparison: Any,
    mode: RepairMode,
    git_sha: str,
) -> dict[str, Any]:
    result = comparison.local if mode == RepairMode.LOCAL_REPAIR else comparison.full
    metrics = result.schedule.metrics
    solver = result.schedule.solver
    comparable = (
        comparison.local_comparable_objective
        if mode == RepairMode.LOCAL_REPAIR
        else comparison.full_comparable_objective
    )
    return {
        "experiment_id": configuration.experiment_id,
        "scenario_id": scenario.id,
        "disruption_type": scenario.disruption.type.value,
        "repair_policy": mode.value,
        "source_order_load": scenario.source_order_load,
        "recovery_order_load": recovery_order_load,
        "solver_status": result.schedule.status.value,
        "solver_time_ms": round(solver.wall_time_seconds * 1_000, 3) if solver else 0,
        "recommended_policy": comparison.recommended_mode.value,
        "comparable_objective": comparable if comparable is not None else "",
        "makespan_minutes": metrics.makespan_minutes,
        "total_tardiness_minutes": metrics.total_tardiness_minutes,
        "on_time_rate_bp": metrics.on_time_rate_bp,
        "overtime_minutes": metrics.total_exact_overtime_minutes,
        "workload_range_bp": metrics.workload_range_bp,
        "risk_exposure_excess": metrics.total_exposure_excess,
        "changed_operations": result.stability.changed_operation_count,
        "machine_changes": result.stability.machine_change_count,
        "worker_changes": result.stability.worker_change_count,
        "start_shift_minutes": result.stability.total_start_shift_minutes,
        "unaffected_changes": result.stability.unaffected_change_count,
        "service_version": package_version("human-centric-scheduler-backend"),
        "ortools_version": package_version("ortools"),
        "git_sha": git_sha,
        "error_code": "" if result.schedule.status in ACCEPTED else "NO_ACCEPTED_SCHEDULE",
        "error_message": "",
    }


def run(configuration: RepairExperimentConfiguration, output: Path, *, force: bool) -> int:
    if output.exists() and any(output.iterdir()) and not force:
        raise FileExistsError("Output directory exists; use --force explicitly.")
    output.mkdir(parents=True, exist_ok=True)
    base = build_target_problem(time_limit_seconds=configuration.solver_time_limit_seconds)
    base = base.model_copy(
        update={
            "solver": base.solver.model_copy(
                update={"search_workers": configuration.solver_search_workers}
            )
        }
    )
    git_sha = _git_sha()
    rows: list[dict[str, Any]] = []

    for scenario in configuration.scenarios:
        source_orders = base.orders[: scenario.source_order_load]
        source_problem = base.model_copy(
            update={
                "algorithm": ScheduleAlgorithm.EDD,
                "orders": source_orders,
                "previous_schedule": None,
                "disruptions": (),
            }
        )
        try:
            source_schedule = schedule_baseline(source_problem, ScheduleAlgorithm.EDD)
            if source_schedule.status not in ACCEPTED:
                raise RuntimeError("EDD source schedule was not accepted.")
            recovery_orders = (
                base.orders
                if scenario.disruption.type == DisruptionType.URGENT_ORDER
                else source_orders
            )
            recovery_problem = base.model_copy(
                update={
                    "orders": recovery_orders,
                    "previous_schedule": _previous_schedule(
                        source_schedule.assignments,
                        scenario.id,
                    ),
                    "disruptions": (scenario.disruption,),
                }
            )
            comparison = compare_repair_strategies(
                ReschedulingRequest(
                    problem=recovery_problem,
                    recovery=RecoverySettings(
                        repair_mode=RepairMode.LOCAL_REPAIR,
                        comparison_tolerance_bp=configuration.comparison_tolerance_bp,
                    ),
                )
            )
            for mode in (RepairMode.LOCAL_REPAIR, RepairMode.FULL_FUTURE):
                rows.append(
                    _result_row(
                        configuration,
                        scenario,
                        len(recovery_orders),
                        comparison,
                        mode,
                        git_sha,
                    )
                )
        except Exception as exc:
            for mode in (RepairMode.LOCAL_REPAIR, RepairMode.FULL_FUTURE):
                rows.append(
                    {
                        "experiment_id": configuration.experiment_id,
                        "scenario_id": scenario.id,
                        "disruption_type": scenario.disruption.type.value,
                        "repair_policy": mode.value,
                        "source_order_load": scenario.source_order_load,
                        "recovery_order_load": len(base.orders),
                        "solver_status": ScheduleStatus.FAILED.value,
                        "recommended_policy": "",
                        "service_version": package_version("human-centric-scheduler-backend"),
                        "ortools_version": package_version("ortools"),
                        "git_sha": git_sha,
                        "error_code": type(exc).__name__,
                        "error_message": str(exc)[:500],
                    }
                )
        print(f"complete {scenario.id}", flush=True)

    results_path = output / "repair_results.csv"
    temporary = results_path.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(results_path)

    manifest = {
        "schemaVersion": "1.0",
        "experimentId": configuration.experiment_id,
        "configurationSha256": _hash_json(configuration.model_dump(mode="json", by_alias=True)),
        "baseProblem": configuration.base_problem,
        "baseProblemSha256": _hash_json(base.model_dump(mode="json", by_alias=True)),
        "gitSha": git_sha,
        "serviceVersion": package_version("human-centric-scheduler-backend"),
        "ortoolsVersion": package_version("ortools"),
        "rowCount": len(rows),
        "status": "COMPLETE",
    }
    (output / "repair_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(rows)} rows to {results_path}", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    configuration = _load_configuration(args.config.resolve())
    return run(configuration, args.output.resolve(), force=args.force)


if __name__ == "__main__":
    raise SystemExit(main())
