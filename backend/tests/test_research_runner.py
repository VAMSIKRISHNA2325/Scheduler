from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path

import pytest

from app.domain.canonical import canonical_json
from app.domain.enums import DisruptionType
from app.domain.models import Disruption
from app.research.models import (
    RepairExperimentConfiguration,
    RepairScenarioDefinition,
    ScenarioDefinition,
)
from app.research.scenarios import generate_scenario
from scripts.analyze_experiments import _paired_t_test, _wilcoxon_signed_rank, analyze
from scripts.run_experiments import _load_configuration, _resolve_problem, run
from scripts.run_repair_experiments import run as run_repairs
from tests.test_simulation import load_problem

BACKEND_ROOT = Path(__file__).parents[1]
SMOKE_CONFIG = BACKEND_ROOT / "research" / "experiment-configs" / "smoke.yaml"


def test_seeded_scenario_is_identical_for_every_method_pair() -> None:
    base = load_problem("03_machine_competition.json")
    definition = ScenarioDefinition(
        id="paired",
        order_load=2,
        due_tightness="tight",
        queue_allowance_minutes=30,
        worker_availability_bp=9_000,
    )

    first = generate_scenario(base, definition, seed=42)
    paired_copy = generate_scenario(base, definition, seed=42)

    assert canonical_json(first) == canonical_json(paired_copy)
    assert [item.due_minute for item in first.orders] == [102, 102]
    assert first.workers[0].availability[0].end == 432


def test_experiment_runner_writes_tidy_provenance_and_resumes_without_duplicates() -> None:
    configuration = _load_configuration(SMOKE_CONFIG)
    with tempfile.TemporaryDirectory(prefix=".m7-test-", dir=BACKEND_ROOT) as temporary:
        output = Path(temporary) / "experiment"

        first_exit = run(
            configuration,
            SMOKE_CONFIG,
            output,
            resume=False,
            force=False,
            smoke=False,
        )
        resumed_exit = run(
            configuration,
            SMOKE_CONFIG,
            output,
            resume=True,
            force=False,
            smoke=False,
        )

        with (output / "results.csv").open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        keys = {(row["scenario_id"], row["method"], row["replication"]) for row in rows}
        seeds_by_replication: dict[str, set[str]] = {}
        for row in rows:
            seeds_by_replication.setdefault(row["replication"], set()).add(row["seed"])

        assert first_exit == resumed_exit == 0
        assert len(rows) == len(keys) == 4
        assert all(len(items) == 1 for items in seeds_by_replication.values())
        assert {row["solver_status"] for row in rows} <= {"OPTIMAL", "FEASIBLE"}
        assert manifest["status"] == "COMPLETE"
        assert manifest["rowCount"] == 4
        assert len(manifest["configurationSha256"]) == 64
        assert manifest["ortoolsVersion"]
        assert manifest["simpyVersion"]


def test_experiment_runner_refuses_implicit_overwrite() -> None:
    configuration = _load_configuration(SMOKE_CONFIG)
    with tempfile.TemporaryDirectory(prefix=".m7-test-", dir=BACKEND_ROOT) as temporary:
        output = Path(temporary) / "existing"
        output.mkdir()
        (output / "keep.txt").write_text("user-owned", encoding="utf-8")

        with pytest.raises(FileExistsError, match="--resume or --force"):
            run(
                configuration,
                SMOKE_CONFIG,
                output,
                resume=False,
                force=False,
                smoke=True,
            )

        assert (output / "keep.txt").read_text(encoding="utf-8") == "user-owned"


def test_builtin_target_reference_is_stable() -> None:
    reference, problem = _resolve_problem(SMOKE_CONFIG, "builtin://target", 2)

    assert reference == "builtin://target"
    assert len(problem.orders) == 30
    assert sum(len(order.operations) for order in problem.orders) == 150
    assert problem.solver.time_limit_seconds == 2
    assert problem.solver.search_workers == 1


def test_paired_t_test_reports_effect_and_two_sided_probability() -> None:
    result = _paired_t_test([1.0, 2.0, 3.0, 4.0, 5.0])

    assert result["mean"] == 3.0
    assert result["t_statistic"] == pytest.approx(4.242640687, rel=1e-8)
    assert result["p_value_two_sided"] == pytest.approx(0.0132355996, rel=1e-6)
    assert result["cohens_dz"] == pytest.approx(1.897366596, rel=1e-8)

    signed_rank = _wilcoxon_signed_rank([-3.0, -2.0, -1.0, 4.0])
    assert signed_rank["nonzero_pairs"] == 4
    assert signed_rank["test_statistic"] == 4.0
    signed_rank_p = signed_rank["p_value_two_sided"]
    assert isinstance(signed_rank_p, (int, float))
    assert 0 <= signed_rank_p <= 1


def test_repair_runner_and_analysis_write_hashed_artifacts() -> None:
    repair_configuration = RepairExperimentConfiguration(
        experiment_id="repair-test",
        solver_time_limit_seconds=1,
        scenarios=(
            RepairScenarioDefinition(
                id="material-delay",
                source_order_load=3,
                disruption=Disruption(
                    id="delay",
                    type=DisruptionType.MATERIAL_DELAY,
                    start_minute=10,
                    order_id="target-order-00",
                    new_material_ready_minute=90,
                ),
            ),
        ),
    )
    result_fields = (
        "experiment_id",
        "scenario_id",
        "method",
        "replication",
        "seed",
        "solver_status",
        "planned_makespan_minutes",
        "planned_total_tardiness_minutes",
        "planned_on_time_rate_bp",
        "planned_workload_range_bp",
        "planned_risk_exposure_excess",
        "planned_estimated_cost_paise",
        "makespan_minutes",
        "total_tardiness_minutes",
        "on_time_rate_bp",
        "workload_range_bp",
        "risk_exposure_excess",
        "estimated_cost_paise",
    )
    with tempfile.TemporaryDirectory(prefix=".m15-test-", dir=BACKEND_ROOT) as temporary:
        root = Path(temporary)
        deterministic = root / "deterministic.csv"
        stochastic = root / "stochastic.csv"
        repair_output = root / "repair"
        analysis_output = root / "analysis"
        for path, offset in ((deterministic, 0), (stochastic, 5)):
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=result_fields)
                writer.writeheader()
                for method, workload in (("EDD", 1200), ("BALANCED_CP_SAT", 800)):
                    for replication in range(2):
                        writer.writerow(
                            {
                                "experiment_id": path.stem,
                                "scenario_id": "scenario",
                                "method": method,
                                "replication": replication,
                                "seed": 100 + replication,
                                "solver_status": "FEASIBLE",
                                "planned_makespan_minutes": 100 + replication,
                                "planned_total_tardiness_minutes": 20 + replication,
                                "planned_on_time_rate_bp": 8000,
                                "planned_workload_range_bp": workload,
                                "planned_risk_exposure_excess": 0,
                                "planned_estimated_cost_paise": 50000,
                                "makespan_minutes": 100 + offset + replication,
                                "total_tardiness_minutes": 20 + offset + replication,
                                "on_time_rate_bp": 8000 - offset,
                                "workload_range_bp": workload,
                                "risk_exposure_excess": 0,
                                "estimated_cost_paise": 50000 + offset,
                            }
                        )

        assert run_repairs(repair_configuration, repair_output, force=False) == 0
        assert (
            analyze(
                (deterministic, stochastic),
                deterministic,
                stochastic,
                repair_output / "repair_results.csv",
                analysis_output,
                force=False,
            )
            == 0
        )
        manifest = json.loads(
            (analysis_output / "analysis_manifest.json").read_text(encoding="utf-8")
        )

        assert manifest["status"] == "COMPLETE"
        assert manifest["rowCounts"]["repairRows"] == 2
        assert (analysis_output / "statistical_tests.csv").exists()
        assert (
            (analysis_output / "method_tradeoff.svg").read_text(encoding="utf-8").startswith("<svg")
        )
        assert manifest["outputs"]["generated_method_table.md"]
