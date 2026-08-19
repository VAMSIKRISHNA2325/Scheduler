from __future__ import annotations

import pytest

from app.scheduling.calendars import MinuteInterval
from app.scheduling.intervals import (
    earliest_available_window,
    earliest_common_window,
    insert_occupied,
    intervals_overlap,
)


def test_half_open_overlap_and_sorted_insertion() -> None:
    first = MinuteInterval(0, 20)
    touching = MinuteInterval(20, 30)

    assert not intervals_overlap(first, touching)
    assert insert_occupied((touching,), first) == (first, touching)
    with pytest.raises(ValueError, match="must not overlap"):
        insert_occupied((first,), MinuteInterval(19, 25))


def test_earliest_window_jumps_over_conflicts_and_never_crosses_break() -> None:
    slot = earliest_available_window(
        (MinuteInterval(0, 100), MinuteInterval(140, 240)),
        (MinuteInterval(10, 40), MinuteInterval(60, 90)),
        duration=50,
        lower_bound=0,
        horizon=240,
    )

    assert slot == MinuteInterval(140, 190)


def test_earliest_common_machine_worker_window_respects_both_occupancies() -> None:
    slot = earliest_common_window(
        (MinuteInterval(0, 200),),
        (MinuteInterval(20, 180),),
        (MinuteInterval(20, 50),),
        (MinuteInterval(50, 80),),
        duration=40,
        lower_bound=0,
        horizon=200,
    )

    assert slot == MinuteInterval(80, 120)
