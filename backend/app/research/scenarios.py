"""Seeded scenario generation shared by every compared scheduling method."""

from __future__ import annotations

import random

from app.domain.models import SchedulingProblem
from app.research.models import ScenarioDefinition

DUE_ALLOWANCE_BP = {"tight": 12_000, "medium": 18_000, "loose": 25_000}


def generate_scenario(
    base: SchedulingProblem,
    definition: ScenarioDefinition,
    seed: int,
) -> SchedulingProblem:
    generator = random.Random(seed)
    requested_load = definition.order_load or len(base.orders)
    if requested_load > len(base.orders):
        raise ValueError("Scenario orderLoad exceeds the base problem order count.")
    selected_ids = set(generator.sample([order.id for order in base.orders], requested_load))
    selected_orders = []
    allowance_bp = DUE_ALLOWANCE_BP[definition.due_tightness]
    for order in base.orders:
        if order.id not in selected_ids:
            continue
        routing_minutes = sum(
            min(option.duration_minutes for option in operation.machine_options)
            for operation in order.operations
        )
        due = (
            order.release_minute
            + (routing_minutes * allowance_bp + 5_000) // 10_000
            + definition.queue_allowance_minutes
        )
        selected_orders.append(order.model_copy(update={"due_minute": due}))

    workers = []
    for worker in base.workers:
        availability = []
        for interval in worker.availability:
            retained = max(
                1,
                (interval.end - interval.start) * definition.worker_availability_bp // 10_000,
            )
            availability.append(interval.model_copy(update={"end": interval.start + retained}))
        total_available = sum(item.end - item.start for item in availability)
        workers.append(
            worker.model_copy(
                update={
                    "availability": tuple(availability),
                    "regular_capacity_minutes": min(
                        worker.regular_capacity_minutes,
                        total_available,
                    ),
                    "max_overtime_minutes": min(
                        worker.max_overtime_minutes,
                        max(0, total_available - worker.regular_capacity_minutes),
                    ),
                }
            )
        )
    return base.model_copy(
        update={
            "orders": tuple(selected_orders),
            "workers": tuple(workers),
            "previous_schedule": None,
            "disruptions": (),
        }
    )
