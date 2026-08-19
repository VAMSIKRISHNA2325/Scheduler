"""Pure half-open interval operations used by every scheduling engine."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.models import AvailabilityInterval


@dataclass(frozen=True, order=True, slots=True)
class MinuteInterval:
    """A half-open minute interval ``[start, end)``."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end <= self.start:
            raise ValueError("Minute intervals must satisfy 0 <= start < end.")

    @property
    def duration(self) -> int:
        return self.end - self.start


def normalize_calendar(
    intervals: Iterable[AvailabilityInterval],
) -> tuple[AvailabilityInterval, ...]:
    """Sort intervals and merge overlaps/touches only within the same kind.

    An overlap between REGULAR and OVERTIME classifications is ambiguous and is
    rejected instead of silently changing payroll semantics.
    """

    ordered = sorted(intervals, key=lambda item: (item.start, item.end, item.kind.value))
    normalized: list[AvailabilityInterval] = []
    for interval in ordered:
        if not normalized:
            normalized.append(interval)
            continue
        previous = normalized[-1]
        if interval.start < previous.end and interval.kind != previous.kind:
            raise ValueError("Availability kinds must not overlap.")
        if interval.kind == previous.kind and interval.start <= previous.end:
            normalized[-1] = AvailabilityInterval(
                start=previous.start,
                end=max(previous.end, interval.end),
                kind=previous.kind,
            )
        else:
            normalized.append(interval)
    return tuple(normalized)


def union_availability(
    intervals: Iterable[AvailabilityInterval | MinuteInterval],
) -> tuple[MinuteInterval, ...]:
    """Return the union of availability, ignoring classifications."""

    ordered = sorted(
        (MinuteInterval(item.start, item.end) for item in intervals),
        key=lambda item: (item.start, item.end),
    )
    union: list[MinuteInterval] = []
    for interval in ordered:
        if union and interval.start <= union[-1].end:
            union[-1] = MinuteInterval(union[-1].start, max(union[-1].end, interval.end))
        else:
            union.append(interval)
    return tuple(union)


def intersect_intervals(
    left: Iterable[AvailabilityInterval | MinuteInterval],
    right: Iterable[AvailabilityInterval | MinuteInterval],
) -> tuple[MinuteInterval, ...]:
    """Intersect two interval collections in linear time after normalization."""

    left_union = union_availability(left)
    right_union = union_availability(right)
    intersections: list[MinuteInterval] = []
    left_index = 0
    right_index = 0
    while left_index < len(left_union) and right_index < len(right_union):
        left_item = left_union[left_index]
        right_item = right_union[right_index]
        start = max(left_item.start, right_item.start)
        end = min(left_item.end, right_item.end)
        if start < end:
            intersections.append(MinuteInterval(start, end))
        if left_item.end <= right_item.end:
            left_index += 1
        else:
            right_index += 1
    return tuple(intersections)


def complement_intervals(
    intervals: Iterable[AvailabilityInterval | MinuteInterval], horizon: int
) -> tuple[MinuteInterval, ...]:
    """Return unavailable gaps inside ``[0, horizon)``."""

    if horizon <= 0:
        raise ValueError("Horizon must be positive.")
    union = union_availability(intervals)
    if any(item.end > horizon for item in union):
        raise ValueError("Availability must stay within the horizon.")
    gaps: list[MinuteInterval] = []
    cursor = 0
    for interval in union:
        if cursor < interval.start:
            gaps.append(MinuteInterval(cursor, interval.start))
        cursor = max(cursor, interval.end)
    if cursor < horizon:
        gaps.append(MinuteInterval(cursor, horizon))
    return tuple(gaps)


def contains_window(
    intervals: Iterable[AvailabilityInterval | MinuteInterval], duration: int
) -> bool:
    """Return whether any continuous availability window fits ``duration``."""

    if duration <= 0:
        return False
    return any(interval.duration >= duration for interval in union_availability(intervals))


def subtract_window(
    intervals: Iterable[AvailabilityInterval],
    blocked_start: int,
    blocked_end: int,
) -> tuple[AvailabilityInterval, ...]:
    """Subtract one half-open blocked window while retaining availability kinds."""

    if blocked_start < 0 or blocked_end <= blocked_start:
        raise ValueError("Blocked windows must satisfy 0 <= start < end.")
    result: list[AvailabilityInterval] = []
    for interval in normalize_calendar(intervals):
        if blocked_end <= interval.start or interval.end <= blocked_start:
            result.append(interval)
            continue
        if interval.start < blocked_start:
            result.append(
                AvailabilityInterval(
                    start=interval.start,
                    end=blocked_start,
                    kind=interval.kind,
                )
            )
        if blocked_end < interval.end:
            result.append(
                AvailabilityInterval(
                    start=blocked_end,
                    end=interval.end,
                    kind=interval.kind,
                )
            )
    return tuple(result)
