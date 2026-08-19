"""Occupied-interval operations and boundary-jumping slot search."""

from __future__ import annotations

from collections.abc import Iterable
from itertools import pairwise

from app.domain.models import AvailabilityInterval
from app.scheduling.calendars import MinuteInterval, intersect_intervals, union_availability


def intervals_overlap(left: MinuteInterval, right: MinuteInterval) -> bool:
    """Return whether two half-open intervals overlap; touching is allowed."""

    return left.start < right.end and right.start < left.end


def validate_occupied(intervals: Iterable[MinuteInterval]) -> tuple[MinuteInterval, ...]:
    ordered = tuple(sorted(intervals))
    for previous, current in pairwise(ordered):
        if intervals_overlap(previous, current):
            raise ValueError("Occupied intervals must not overlap.")
    return ordered


def insert_occupied(
    occupied: Iterable[MinuteInterval], interval: MinuteInterval
) -> tuple[MinuteInterval, ...]:
    """Insert one occupied interval while preserving sorted no-overlap state."""

    return validate_occupied((*occupied, interval))


def earliest_available_window(
    availability: Iterable[AvailabilityInterval | MinuteInterval],
    occupied: Iterable[MinuteInterval],
    *,
    duration: int,
    lower_bound: int,
    horizon: int,
) -> MinuteInterval | None:
    if duration <= 0 or lower_bound < 0 or horizon <= 0:
        raise ValueError("Slot search requires positive duration/horizon and non-negative bounds.")
    windows = union_availability(availability)
    blocked = union_availability(occupied)
    for window in windows:
        window_end = min(window.end, horizon)
        cursor = max(window.start, lower_bound)
        if cursor + duration > window_end:
            continue
        for conflict in blocked:
            if conflict.end <= cursor:
                continue
            if conflict.start >= window_end:
                break
            if cursor + duration <= conflict.start:
                return MinuteInterval(cursor, cursor + duration)
            if conflict.start < cursor + duration and cursor < conflict.end:
                cursor = conflict.end
                if cursor + duration > window_end:
                    break
        if cursor + duration <= window_end:
            return MinuteInterval(cursor, cursor + duration)
    return None


def earliest_common_window(
    machine_availability: Iterable[AvailabilityInterval | MinuteInterval],
    worker_availability: Iterable[AvailabilityInterval | MinuteInterval],
    machine_occupied: Iterable[MinuteInterval],
    worker_occupied: Iterable[MinuteInterval],
    *,
    duration: int,
    lower_bound: int,
    horizon: int,
) -> MinuteInterval | None:
    """Find the earliest continuous slot shared by both resources."""

    common_availability = intersect_intervals(machine_availability, worker_availability)
    blocked = union_availability((*machine_occupied, *worker_occupied))
    return earliest_available_window(
        common_availability,
        blocked,
        duration=duration,
        lower_bound=lower_bound,
        horizon=horizon,
    )
