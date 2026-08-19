"""Deterministic feasible machine-worker candidate generation."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.models import Machine, Operation, SchedulingProblem, Worker
from app.scheduling.calendars import contains_window, intersect_intervals


@dataclass(frozen=True, order=True, slots=True)
class Candidate:
    operation_id: str
    machine_id: str
    worker_id: str
    duration: int
    setup: int
    processing: int


def worker_is_qualified(worker: Worker, operation: Operation) -> bool:
    return all(
        worker.skills.get(skill, 0) >= required_level
        for skill, required_level in operation.required_skills.items()
    ) and operation.required_certifications.issubset(worker.certifications)


def generate_operation_candidates(
    operation: Operation,
    machines_by_id: dict[str, Machine],
    workers: tuple[Worker, ...],
    horizon: int,
) -> tuple[Candidate, ...]:
    """Generate sorted candidates that have a continuous common calendar window."""

    candidates: list[Candidate] = []
    for option in sorted(operation.machine_options, key=lambda item: item.machine_id):
        machine = machines_by_id.get(option.machine_id)
        if machine is None or option.duration_minutes > horizon:
            continue
        for worker in sorted(workers, key=lambda item: item.id):
            if not worker_is_qualified(worker, operation):
                continue
            common = intersect_intervals(machine.availability, worker.availability)
            if contains_window(common, option.duration_minutes):
                candidates.append(
                    Candidate(
                        operation_id=operation.id,
                        machine_id=machine.id,
                        worker_id=worker.id,
                        duration=option.duration_minutes,
                        setup=option.setup_minutes,
                        processing=option.processing_minutes,
                    )
                )
    return tuple(sorted(candidates))


def generate_candidates(problem: SchedulingProblem) -> dict[str, tuple[Candidate, ...]]:
    machines = {machine.id: machine for machine in problem.machines}
    return {
        operation.id: generate_operation_candidates(
            operation,
            machines,
            problem.workers,
            problem.metadata.horizon_minutes,
        )
        for order in sorted(problem.orders, key=lambda item: item.id)
        for operation in sorted(order.operations, key=lambda item: (item.sequence_no, item.id))
    }
