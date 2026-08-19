"""Deterministic 150-operation target fixture for controlled solver smoke tests."""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.enums import ScheduleAlgorithm
from app.domain.models import (
    AvailabilityInterval,
    Machine,
    MachineOption,
    Operation,
    Order,
    ProblemMetadata,
    SchedulingProblem,
    SolverSettings,
    Worker,
)


def build_target_problem(*, time_limit_seconds: int = 20) -> SchedulingProblem:
    horizon = 1_440
    machines = tuple(
        Machine(
            id=f"target-machine-{index}",
            code=f"TM-{index + 1:02d}",
            hourly_cost_paise=60_000 + index * 2_000,
            availability=(AvailabilityInterval(start=0, end=horizon),),
        )
        for index in range(5)
    )
    workers = tuple(
        Worker(
            id=f"target-worker-{index}",
            code=f"TW-{index + 1:02d}",
            skills={f"SKILL-{index // 2}": 3 + index % 2},
            regular_capacity_minutes=1_200,
            max_overtime_minutes=240,
            risk_exposure_limit=4_000,
            availability=(AvailabilityInterval(start=0, end=horizon),),
        )
        for index in range(10)
    )
    orders: list[Order] = []
    for order_index in range(30):
        operations = tuple(
            Operation(
                id=f"target-operation-{order_index:02d}-{sequence}",
                sequence_no=sequence + 1,
                code=f"OP-{sequence + 1}",
                risk_score=1 + (order_index + sequence) % 5,
                required_skills={f"SKILL-{sequence}": 2},
                machine_options=(
                    MachineOption(
                        machine_id=f"target-machine-{sequence}",
                        setup_minutes=2 + order_index % 2,
                        processing_minutes=8 + order_index % 5 + sequence % 3,
                    ),
                ),
            )
            for sequence in range(5)
        )
        orders.append(
            Order(
                id=f"target-order-{order_index:02d}",
                code=f"TO-{order_index + 1:03d}",
                quantity=1,
                release_minute=(order_index % 6) * 10,
                material_ready_minute=(order_index % 6) * 10,
                due_minute=500 + order_index * 8,
                priority=1 + order_index % 5,
                late_penalty_paise_per_minute=100 + order_index * 5,
                operations=operations,
            )
        )
    return SchedulingProblem(
        metadata=ProblemMetadata(
            problem_id="target-150-operation-fixture",
            planning_start_utc=datetime(2026, 8, 10, tzinfo=UTC),
            horizon_minutes=horizon,
        ),
        algorithm=ScheduleAlgorithm.CP_SAT,
        machines=machines,
        workers=workers,
        orders=tuple(orders),
        solver=SolverSettings(
            time_limit_seconds=time_limit_seconds,
            random_seed=12345,
            search_workers=2,
        ),
    )
