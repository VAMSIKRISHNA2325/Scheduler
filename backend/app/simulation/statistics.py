"""Dependency-light descriptive statistics and Student-t confidence intervals."""

from __future__ import annotations

import math
import statistics

from app.domain.models import StatisticalSummary

T_CRITICAL_975 = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
}


def summarize(values: list[int | float]) -> StatisticalSummary:
    if not values:
        raise ValueError("At least one value is required for a statistical summary.")
    numeric = [float(value) for value in values]
    count = len(numeric)
    mean = statistics.fmean(numeric)
    standard_deviation = statistics.stdev(numeric) if count > 1 else 0.0
    ci_low: float | None = None
    ci_high: float | None = None
    if count > 1:
        critical = T_CRITICAL_975[count - 1]
        margin = critical * standard_deviation / math.sqrt(count)
        ci_low = mean - margin
        ci_high = mean + margin
    return StatisticalSummary(
        count=count,
        mean=mean,
        standard_deviation=standard_deviation,
        minimum=min(numeric),
        maximum=max(numeric),
        median=statistics.median(numeric),
        confidence_interval_95_low=ci_low,
        confidence_interval_95_high=ci_high,
    )
