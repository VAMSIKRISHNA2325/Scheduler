"""Pure invariant tests for the synthetic human layer added to Brandimarte MK03."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from app.research.fjsp.human_layer import MK03_ANCHOR, HumanizedFjspDataset, synthesize_mk03
from app.research.fjsp.parser import parse_fjsp
from app.scheduling.limits import MAX_CANDIDATES, MAX_OPERATIONS

MK03_PATH = Path(__file__).resolve().parents[1] / "research" / "datasets" / "mk03" / "mk03.txt"
CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")


@lru_cache(maxsize=1)
def _dataset() -> HumanizedFjspDataset:
    instance = parse_fjsp(MK03_PATH.read_text(encoding="utf-8"), name="mk03")
    return synthesize_mk03(instance)


def test_archetypes_match_the_independently_verified_mk03_table() -> None:
    expected = (
        (((0, 7), (3, 11), (5, 13), (7, 3)), 7, 3, 13, 10),
        (((0, 9), (1, 18), (2, 13), (3, 11), (5, 18)), 0, 9, 18, 14),
        (((0, 12), (1, 10), (2, 14), (4, 10), (7, 5)), 7, 5, 14, 11),
        (((0, 17),), 0, 17, 17, 12),
        (((1, 1), (2, 19), (4, 7), (6, 2)), 1, 1, 19, 9),
        (((1, 1), (3, 13)), 1, 1, 13, 9),
        (((2, 3), (4, 5)), 2, 3, 5, 7),
        (((2, 16), (5, 11), (6, 3), (7, 18)), 6, 3, 18, 11),
        (((2, 18), (3, 5)), 3, 5, 18, 11),
        (((3, 5), (4, 2), (7, 18)), 4, 2, 18, 8),
        (((3, 5), (4, 19), (6, 15), (7, 11)), 3, 5, 19, 9),
        (((4, 2),), 4, 2, 2, 8),
        (((4, 6), (5, 3)), 5, 3, 6, 10),
        (((5, 2), (6, 15), (7, 19)), 5, 2, 19, 10),
        (((5, 15), (6, 13)), 6, 13, 15, 11),
    )
    actual = tuple(
        (
            archetype.alternatives,
            archetype.primary_machine_index,
            archetype.minimum_processing_minutes,
            archetype.maximum_processing_minutes,
            archetype.uses,
        )
        for archetype in _dataset().archetypes
    )
    assert actual == expected
    assert sum(archetype.uses for archetype in _dataset().archetypes) == 150


def test_each_operation_has_one_skill_requirement_and_a_machine_option() -> None:
    operations = _dataset().operations
    assert len(operations) == 150
    assert all(operation.skill_code for operation in operations)
    assert all(len(operation.machine_options) >= 1 for operation in operations)


def test_every_operation_has_exactly_three_currently_qualified_workers() -> None:
    dataset = _dataset()
    for operation in dataset.operations:
        qualified = [
            worker
            for worker in dataset.workers
            if any(
                worker_skill.skill_code == operation.skill_code
                and worker_skill.level >= operation.minimum_skill_level
                and (
                    worker_skill.certified_until is None
                    or worker_skill.certified_until >= MK03_ANCHOR.date()
                )
                for worker_skill in worker.skills
            )
        ]
        assert len(qualified) == 3


def test_risk_and_skill_levels_respect_database_ranges() -> None:
    dataset = _dataset()
    assert all(1 <= operation.ergonomic_risk_score <= 5 for operation in dataset.operations)
    assert all(1 <= operation.minimum_skill_level <= 5 for operation in dataset.operations)
    assert all(
        1 <= worker_skill.level <= 5 for worker in dataset.workers for worker_skill in worker.skills
    )


def test_machine_durations_are_positive_and_setup_is_machine_consistent() -> None:
    dataset = _dataset()
    setup_by_machine = {machine.code: machine.default_setup_minutes for machine in dataset.machines}
    for operation in dataset.operations:
        for option in operation.machine_options:
            assert option.run_minutes_per_unit > 0
            assert option.setup_minutes >= 0
            assert option.setup_minutes == setup_by_machine[option.machine_code]


def test_codes_keys_and_per_product_operation_codes_are_valid_and_unique() -> None:
    dataset = _dataset()
    bounded_codes = [
        *(skill.code for skill in dataset.skills),
        *(machine.code for machine in dataset.machines),
        *(worker.code for worker in dataset.workers),
        *(product.code for product in dataset.products),
        *(operation.code for operation in dataset.operations),
    ]
    assert all(code.startswith("MK03-") for code in bounded_codes)
    assert all(CODE_PATTERN.fullmatch(code) for code in bounded_codes)
    assert all(len(code) <= 32 for code in bounded_codes)
    assert all(order.code.startswith("MK03-") and len(order.code) <= 40 for order in dataset.orders)
    assert all(CODE_PATTERN.fullmatch(order.code) for order in dataset.orders)
    assert all(
        key.startswith("MK03-")
        for key in (
            dataset.calendar.key,
            *(skill.key for skill in dataset.skills),
            *(machine.key for machine in dataset.machines),
            *(worker.key for worker in dataset.workers),
            *(product.key for product in dataset.products),
            *(operation.key for operation in dataset.operations),
            *(
                option.key
                for operation in dataset.operations
                for option in operation.machine_options
            ),
            *(order.key for order in dataset.orders),
        )
    )
    product_operation_pairs = [
        (product.code, operation.code)
        for product in dataset.products
        for operation in product.operations
    ]
    assert len(product_operation_pairs) == len(set(product_operation_pairs))


def test_due_dates_are_strictly_after_release_dates() -> None:
    assert all(
        order.due_offset_minutes > order.release_offset_minutes for order in _dataset().orders
    )


def test_problem_size_fits_operation_and_candidate_limits_exactly() -> None:
    dataset = _dataset()
    assert len(dataset.operations) == 150
    assert len(dataset.operations) <= MAX_OPERATIONS
    assert dataset.machine_option_count == 451
    assert dataset.candidate_count == 451 * 3 == 1_353
    assert dataset.candidate_count <= MAX_CANDIDATES


def test_worker_capacity_is_inside_the_deliberate_utilization_band() -> None:
    dataset = _dataset()
    capacities = {worker.regular_capacity_minutes_per_day for worker in dataset.workers}
    assert len(capacities) == 1
    utilization = dataset.total_work_minutes / (len(dataset.workers) * capacities.pop())
    assert 0.75 <= utilization <= 0.95
    assert all(worker.max_overtime_minutes_per_day == 60 for worker in dataset.workers)


def test_risk_limits_are_positive_and_derived_from_total_exposure() -> None:
    dataset = _dataset()
    expected = -(-11 * dataset.total_exposure // (10 * len(dataset.workers)))
    assert all(worker.risk_exposure_limit_per_day == expected for worker in dataset.workers)
    assert all(worker.risk_exposure_limit_per_day > 0 for worker in dataset.workers)


def test_worker_skill_sliding_windows_have_the_documented_shape() -> None:
    dataset = _dataset()
    assert sum(len(worker.skills) for worker in dataset.workers) == 24
    windows = {
        skill.code: tuple(
            worker.code
            for worker in dataset.workers
            if any(item.skill_code == skill.code for item in worker.skills)
        )
        for skill in dataset.skills
    }
    assert all(len(window) == 3 for window in windows.values())
    assert len(set(windows.values())) == 6


def test_calendar_and_order_classification_match_the_closed_form_rules() -> None:
    dataset = _dataset()
    pattern = dataset.calendar.weekly_pattern()
    assert pattern["sunday"] == []
    assert all(len(pattern[day]) == 3 for day in pattern if day != "sunday")
    assert [order.tightness for order in dataset.orders].count("TIGHT") == 5
    assert [order.tightness for order in dataset.orders].count("MEDIUM") == 6
    assert [order.tightness for order in dataset.orders].count("LOOSE") == 4
    assert all(order.notes == f"MK03-{order.tightness}" for order in dataset.orders)
