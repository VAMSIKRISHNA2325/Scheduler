"""Generate reproducible research tables, paired tests and SVG figures."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

ACCEPTED = {"OPTIMAL", "FEASIBLE"}
METRICS = (
    "makespan_minutes",
    "total_tardiness_minutes",
    "on_time_rate_bp",
    "workload_range_bp",
    "risk_exposure_excess",
    "estimated_cost_paise",
)
PLANNED_METRICS = {
    "makespan_minutes": "planned_makespan_minutes",
    "total_tardiness_minutes": "planned_total_tardiness_minutes",
    "on_time_rate_bp": "planned_on_time_rate_bp",
    "workload_range_bp": "planned_workload_range_bp",
    "risk_exposure_excess": "planned_risk_exposure_excess",
    "estimated_cost_paise": "planned_estimated_cost_paise",
}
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
    10: 2.228,
    11: 2.201,
    12: 2.179,
    13: 2.160,
    14: 2.145,
    15: 2.131,
    16: 2.120,
    17: 2.110,
    18: 2.101,
    19: 2.093,
    20: 2.086,
    21: 2.080,
    22: 2.074,
    23: 2.069,
    24: 2.064,
    25: 2.060,
    26: 2.056,
    27: 2.052,
    28: 2.048,
    29: 2.045,
    30: 2.042,
}


def _read_rows(paths: Iterable[Path]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in paths:
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def _number(row: dict[str, str], field: str) -> float | None:
    value = row.get(field, "")
    return float(value) if value not in {"", None} else None


def _critical_975(degrees_of_freedom: int) -> float:
    return T_CRITICAL_975.get(degrees_of_freedom, 1.96)


def _summary(values: Sequence[float]) -> dict[str, float | int | None]:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "stddev": None,
            "minimum": None,
            "maximum": None,
            "median": None,
            "ci95_low": None,
            "ci95_high": None,
        }
    count = len(values)
    mean = statistics.fmean(values)
    stddev = statistics.stdev(values) if count > 1 else 0.0
    margin = _critical_975(count - 1) * stddev / math.sqrt(count) if count > 1 else None
    return {
        "count": count,
        "mean": mean,
        "stddev": stddev,
        "minimum": min(values),
        "maximum": max(values),
        "median": statistics.median(values),
        "ci95_low": mean - margin if margin is not None else None,
        "ci95_high": mean + margin if margin is not None else None,
    }


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    maximum_iterations = 200
    epsilon = 3e-14
    minimum = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < minimum:
        d = minimum
    d = 1.0 / d
    result = d
    for iteration in range(1, maximum_iterations + 1):
        even = 2 * iteration
        numerator = iteration * (b - iteration) * x / ((qam + even) * (a + even))
        d = 1.0 + numerator * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + numerator / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        result *= d * c
        numerator = -(a + iteration) * (qab + iteration) * x / ((a + even) * (qap + even))
        d = 1.0 + numerator * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + numerator / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        delta = d * c
        result *= delta
        if abs(delta - 1.0) < epsilon:
            break
    return result


def _regularized_beta(x: float, a: float, b: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1.0 - front * _beta_continued_fraction(b, a, 1.0 - x) / b


def _paired_t_test(differences: Sequence[float]) -> dict[str, float | int | None]:
    summary = _summary(differences)
    count = len(differences)
    if count < 2:
        return {**summary, "t_statistic": None, "p_value_two_sided": None, "cohens_dz": None}
    mean_value = summary["mean"]
    stddev_value = summary["stddev"]
    assert isinstance(mean_value, (int, float))
    assert isinstance(stddev_value, (int, float))
    mean = float(mean_value)
    stddev = float(stddev_value)
    if stddev == 0:
        statistic = 0.0 if mean == 0 else math.copysign(math.inf, mean)
        p_value = 1.0 if mean == 0 else 0.0
        effect = 0.0 if mean == 0 else math.copysign(math.inf, mean)
    else:
        statistic = mean / (stddev / math.sqrt(count))
        x = (count - 1) / ((count - 1) + statistic * statistic)
        p_value = _regularized_beta(x, (count - 1) / 2.0, 0.5)
        effect = mean / stddev
    return {
        **summary,
        "t_statistic": statistic,
        "p_value_two_sided": p_value,
        "cohens_dz": effect,
    }


def _adjusted_skewness(values: Sequence[float]) -> float:
    count = len(values)
    if count < 3:
        return 0.0
    mean = float(statistics.fmean(values))
    second = float(statistics.fmean((value - mean) ** 2 for value in values))
    if second == 0:
        return 0.0
    third = float(statistics.fmean((value - mean) ** 3 for value in values))
    unadjusted = float(third / second**1.5)
    return math.sqrt(count * (count - 1)) / (count - 2) * unadjusted


def _wilcoxon_signed_rank(differences: Sequence[float]) -> dict[str, float | int | None]:
    nonzero = [value for value in differences if value != 0]
    count = len(nonzero)
    summary = _summary(differences)
    if not nonzero:
        return {
            **summary,
            "test_statistic": 0.0,
            "p_value_two_sided": 1.0,
            "rank_biserial": 0.0,
            "nonzero_pairs": 0,
        }
    ordered = sorted(enumerate(nonzero), key=lambda item: abs(item[1]))
    ranks = [0.0] * count
    tie_sizes: list[int] = []
    position = 0
    while position < count:
        end = position + 1
        while end < count and abs(ordered[end][1]) == abs(ordered[position][1]):
            end += 1
        average_rank = ((position + 1) + end) / 2
        for item_index in range(position, end):
            ranks[ordered[item_index][0]] = average_rank
        tie_sizes.append(end - position)
        position = end
    positive = sum(rank for rank, value in zip(ranks, nonzero, strict=True) if value > 0)
    negative = sum(rank for rank, value in zip(ranks, nonzero, strict=True) if value < 0)
    statistic = min(positive, negative)
    expected = count * (count + 1) / 4
    variance = count * (count + 1) * (2 * count + 1) / 24
    variance -= sum(size**3 - size for size in tie_sizes) / 48
    if variance == 0:
        p_value = 1.0 if positive == negative else 0.0
    else:
        z_score = max(0.0, abs(positive - expected) - 0.5) / math.sqrt(variance)
        p_value = math.erfc(z_score / math.sqrt(2))
    total_rank = positive + negative
    return {
        **summary,
        "test_statistic": statistic,
        "p_value_two_sided": p_value,
        "rank_biserial": (positive - negative) / total_rank if total_rank else 0.0,
        "nonzero_pairs": count,
    }


def _write_csv(path: Path, rows: Sequence[dict[str, Any]], fields: Sequence[str]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def _method_summary(rows: Sequence[dict[str, str]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[(row["experiment_id"], row["method"])].append(row)
    output: list[dict[str, Any]] = []
    for (experiment_id, method), group in sorted(grouped.items()):
        accepted = [item for item in group if item["solver_status"] in ACCEPTED]
        record: dict[str, Any] = {
            "experiment_id": experiment_id,
            "method": method,
            "row_count": len(group),
            "accepted_rows": len(accepted),
            "feasibility_rate_bp": round(len(accepted) * 10_000 / len(group)),
            "solver_status_distribution": json.dumps(
                dict(sorted(Counter(item["solver_status"] for item in group).items())),
                sort_keys=True,
            ),
        }
        for metric in METRICS:
            values = [value for item in accepted if (value := _number(item, metric)) is not None]
            summary = _summary(values)
            record[f"{metric}_mean"] = summary["mean"]
            record[f"{metric}_stddev"] = summary["stddev"]
            record[f"{metric}_ci95_low"] = summary["ci95_low"]
            record[f"{metric}_ci95_high"] = summary["ci95_high"]
        output.append(record)
    return output


def _confidence_intervals(rows: Sequence[dict[str, str]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str], list[float]] = defaultdict(list)
    for row in rows:
        if row["solver_status"] not in ACCEPTED:
            continue
        for metric in METRICS:
            value = _number(row, metric)
            if value is not None:
                grouped[(row["experiment_id"], row["scenario_id"], row["method"], metric)].append(
                    value
                )
    output: list[dict[str, Any]] = []
    for key, values in sorted(grouped.items()):
        summary = _summary(values)
        output.append(
            {
                "experiment_id": key[0],
                "scenario_id": key[1],
                "method": key[2],
                "metric": key[3],
                **summary,
            }
        )
    return output


def _deterministic_gaps(
    deterministic: Sequence[dict[str, str]],
    stochastic: Sequence[dict[str, str]],
) -> list[dict[str, Any]]:
    deterministic_by_key = {
        (row["scenario_id"], row["method"], row["replication"]): row
        for row in deterministic
        if row["solver_status"] in ACCEPTED
    }
    output: list[dict[str, Any]] = []
    for row in stochastic:
        key = (row["scenario_id"], row["method"], row["replication"])
        planned = deterministic_by_key.get(key)
        if planned is None or row["solver_status"] not in ACCEPTED:
            continue
        for metric in METRICS:
            deterministic_value = _number(row, PLANNED_METRICS[metric])
            stochastic_value = _number(row, metric)
            if deterministic_value is None or stochastic_value is None:
                continue
            difference = stochastic_value - deterministic_value
            output.append(
                {
                    "scenario_id": row["scenario_id"],
                    "method": row["method"],
                    "replication": row["replication"],
                    "seed": row["seed"],
                    "metric": metric,
                    "comparison_source": "same_schedule_planned_metrics",
                    "deterministic_value": deterministic_value,
                    "stochastic_value": stochastic_value,
                    "absolute_difference": difference,
                    "percentage_difference": (
                        difference * 100 / deterministic_value if deterministic_value != 0 else ""
                    ),
                }
            )
    return output


def _gap_summary(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["method"]), str(row["metric"]))].append(float(row["absolute_difference"]))
    output: list[dict[str, Any]] = []
    for (method, metric), values in sorted(grouped.items()):
        output.append({"method": method, "metric": metric, **_summary(values)})
    return output


def _paired_tests(rows: Sequence[dict[str, str]]) -> list[dict[str, Any]]:
    by_method: dict[str, dict[tuple[str, str], dict[str, str]]] = defaultdict(dict)
    for row in rows:
        if row["solver_status"] in ACCEPTED:
            by_method[row["method"]][(row["scenario_id"], row["replication"])] = row
    reference_name = "BALANCED_CP_SAT"
    reference = by_method.get(reference_name, {})
    tests: list[dict[str, Any]] = []
    for comparator, observations in sorted(by_method.items()):
        if comparator == reference_name:
            continue
        common = sorted(reference.keys() & observations.keys())
        for metric in METRICS:
            differences: list[float] = []
            for key in common:
                reference_value = _number(reference[key], metric)
                comparator_value = _number(observations[key], metric)
                if reference_value is not None and comparator_value is not None:
                    differences.append(reference_value - comparator_value)
            skewness = _adjusted_skewness(differences)
            use_t_test = len(differences) >= 8 and abs(skewness) <= 1.0
            if use_t_test:
                result = _paired_t_test(differences)
                test_name = "paired_t"
                statistic = result["t_statistic"]
                effect_size = result["cohens_dz"]
                effect_size_type = "cohens_dz"
            else:
                result = _wilcoxon_signed_rank(differences)
                test_name = "wilcoxon_signed_rank_normal_approximation"
                statistic = result["test_statistic"]
                effect_size = result["rank_biserial"]
                effect_size_type = "rank_biserial"
            tests.append(
                {
                    "reference_method": reference_name,
                    "comparator_method": comparator,
                    "metric": metric,
                    "pair_count": result["count"],
                    "mean_difference_reference_minus_comparator": result["mean"],
                    "difference_ci95_low": result["ci95_low"],
                    "difference_ci95_high": result["ci95_high"],
                    "test_statistic": statistic,
                    "p_value_two_sided": result["p_value_two_sided"],
                    "effect_size": effect_size,
                    "effect_size_type": effect_size_type,
                    "test": test_name,
                    "adjusted_skewness": skewness,
                    "assumption_note": (
                        "Paired t is selected for at least eight pairs with absolute adjusted "
                        "skewness at most one; otherwise a Wilcoxon normal approximation is used."
                    ),
                }
            )
    for metric in METRICS:
        family = [item for item in tests if item["metric"] == metric]
        ordered = sorted(
            family,
            key=lambda item: (
                float(item["p_value_two_sided"]) if item["p_value_two_sided"] is not None else 1.0
            ),
        )
        previous = 0.0
        for rank, item in enumerate(ordered):
            raw = float(item["p_value_two_sided"]) if item["p_value_two_sided"] is not None else 1.0
            adjusted = max(previous, min(1.0, raw * (len(ordered) - rank)))
            item["holm_adjusted_p_value"] = adjusted
            previous = adjusted
    return tests


def _tradeoff(rows: Sequence[dict[str, str]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["solver_status"] in ACCEPTED:
            grouped[row["method"]].append(row)
    output: list[dict[str, Any]] = []
    for method, group in sorted(grouped.items()):
        record: dict[str, Any] = {"method": method, "accepted_rows": len(group)}
        for metric in METRICS:
            values = [value for item in group if (value := _number(item, metric)) is not None]
            record[f"mean_{metric}"] = statistics.fmean(values) if values else ""
        output.append(record)
    return output


def _repair_outputs(
    rows: Sequence[dict[str, str]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_scenario: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for row in rows:
        grouped[row["repair_policy"]].append(row)
        by_scenario[row["scenario_id"]][row["repair_policy"]] = row
    summary_rows: list[dict[str, Any]] = []
    repair_metrics = (
        "makespan_minutes",
        "total_tardiness_minutes",
        "workload_range_bp",
        "changed_operations",
        "start_shift_minutes",
        "unaffected_changes",
    )
    for policy, group in sorted(grouped.items()):
        accepted = [item for item in group if item["solver_status"] in ACCEPTED]
        record: dict[str, Any] = {
            "repair_policy": policy,
            "scenario_count": len(group),
            "accepted_scenarios": len(accepted),
            "feasibility_rate_bp": round(len(accepted) * 10_000 / len(group)),
        }
        for metric in repair_metrics:
            values = [value for item in accepted if (value := _number(item, metric)) is not None]
            record[f"mean_{metric}"] = statistics.fmean(values) if values else ""
        summary_rows.append(record)
    comparison_rows: list[dict[str, Any]] = []
    for scenario, policies in sorted(by_scenario.items()):
        local = policies.get("LOCAL_REPAIR")
        full = policies.get("FULL_FUTURE")
        if local is None or full is None:
            continue
        record = {
            "scenario_id": scenario,
            "disruption_type": local["disruption_type"],
            "local_status": local["solver_status"],
            "full_status": full["solver_status"],
            "recommended_policy": local["recommended_policy"],
        }
        for metric in repair_metrics:
            local_value = _number(local, metric)
            full_value = _number(full, metric)
            record[f"local_{metric}"] = local_value if local_value is not None else ""
            record[f"full_{metric}"] = full_value if full_value is not None else ""
            record[f"local_minus_full_{metric}"] = (
                local_value - full_value
                if local_value is not None and full_value is not None
                else ""
            )
        comparison_rows.append(record)
    return summary_rows, comparison_rows


def _svg_open(width: int, height: int) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">'
    )


def _svg_text(
    x: float,
    y: float,
    value: str | float,
    *,
    size: int = 12,
    anchor: str | None = None,
    transform: str | None = None,
) -> str:
    attributes = [
        f'x="{x}"',
        f'y="{y}"',
        'font-family="sans-serif"',
        f'font-size="{size}"',
        'fill="#17242b"',
    ]
    if anchor:
        attributes.append(f'text-anchor="{anchor}"')
    if transform:
        attributes.append(f'transform="{transform}"')
    return f"<text {' '.join(attributes)}>{html.escape(str(value))}</text>"


def _svg_line(x1: float, y1: float, x2: float, y2: float) -> str:
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#17242b"/>'


def _svg_bar(
    x: float,
    y: float,
    width: float,
    height: float,
    color: str,
    label: str,
    value: float,
) -> str:
    return (
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" '
        f'height="{height:.2f}" fill="{color}"><title>'
        f"{html.escape(label)}: {value:.2f}</title></rect>"
    )


def _scatter_svg(rows: Sequence[dict[str, Any]]) -> str:
    width, height = 860, 520
    left, top, plot_width, plot_height = 100, 50, 690, 370
    x_values = [float(item["mean_total_tardiness_minutes"]) for item in rows]
    y_values = [float(item["mean_workload_range_bp"]) for item in rows]
    x_min, x_max = min(x_values, default=0.0), max(x_values, default=1.0)
    y_min, y_max = min(y_values, default=0.0), max(y_values, default=1.0)
    x_span = max(1.0, x_max - x_min)
    y_span = max(1.0, y_max - y_min)
    parts = [
        _svg_open(width, height),
        '<rect width="100%" height="100%" fill="#f7f2e8"/>',
        _svg_text(430, 28, "Delivery-workload trade-off", size=20, anchor="middle"),
        _svg_line(left, top + plot_height, left + plot_width, top + plot_height),
        _svg_line(left, top, left, top + plot_height),
        _svg_text(
            left + plot_width / 2,
            490,
            "Mean tardiness (minutes; lower is better)",
            size=14,
            anchor="middle",
        ),
        _svg_text(
            24,
            top + plot_height / 2,
            "Mean workload range (bp; lower is better)",
            size=14,
            anchor="middle",
            transform=f"rotate(-90 24 {top + plot_height / 2})",
        ),
    ]
    colors = ("#9b3d24", "#176b73", "#c17a16", "#56488a", "#335c3a", "#7c3f58", "#44566c")
    for index, item in enumerate(rows):
        x_value = float(item["mean_total_tardiness_minutes"])
        y_value = float(item["mean_workload_range_bp"])
        x = left + (x_value - x_min) / x_span * plot_width
        y = top + plot_height - (y_value - y_min) / y_span * plot_height
        label = str(item["method"])
        color = colors[index % len(colors)]
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="7" fill="{color}"/>')
        parts.append(_svg_text(x + 10, y - 8, label))
    parts.extend(
        [
            _svg_text(left, top + plot_height + 22, f"{x_min:.1f}", size=11),
            _svg_text(
                left + plot_width,
                top + plot_height + 22,
                f"{x_max:.1f}",
                size=11,
                anchor="end",
            ),
            _svg_text(
                left - 10,
                top + plot_height,
                f"{y_min:.1f}",
                size=11,
                anchor="end",
            ),
            _svg_text(left - 10, top + 5, f"{y_max:.1f}", size=11, anchor="end"),
            "</svg>\n",
        ]
    )
    return "".join(parts)


def _bar_svg(
    title: str,
    rows: Sequence[dict[str, Any]],
    label_field: str,
    value_fields: tuple[tuple[str, str, str], ...],
) -> str:
    width, height = 920, 520
    left, top, plot_width, plot_height = 90, 55, 770, 360
    values = [float(item[field] or 0) for item in rows for field, _, _ in value_fields]
    maximum = max(values, default=1.0) or 1.0
    group_width = plot_width / max(1, len(rows))
    bar_width = group_width / (len(value_fields) + 1)
    parts = [
        _svg_open(width, height),
        '<rect width="100%" height="100%" fill="#f7f2e8"/>',
        _svg_text(460, 30, title, size=20, anchor="middle"),
        _svg_line(left, top + plot_height, left + plot_width, top + plot_height),
        _svg_line(left, top, left, top + plot_height),
    ]
    for group_index, item in enumerate(rows):
        group_x = left + group_index * group_width
        for value_index, (field, label, color) in enumerate(value_fields):
            value = float(item[field] or 0)
            bar_height = value / maximum * plot_height
            x = group_x + (value_index + 0.5) * bar_width
            y = top + plot_height - bar_height
            parts.append(_svg_bar(x, y, bar_width * 0.8, bar_height, color, label, value))
        label = str(item[label_field])
        parts.append(
            _svg_text(
                group_x + group_width / 2,
                top + plot_height + 20,
                label,
                size=10,
                anchor="middle",
            )
        )
    legend_x = left
    for _, label, color in value_fields:
        parts.append(f'<rect x="{legend_x}" y="465" width="14" height="14" fill="{color}"/>')
        parts.append(_svg_text(legend_x + 20, 477, label))
        legend_x += 210
    parts.append("</svg>\n")
    return "".join(parts)


def _write_generated_table(path: Path, tradeoff: Sequence[dict[str, Any]]) -> None:
    lines = [
        "# Generated selected-stochastic method table",
        "",
        (
            "| Method | Accepted rows | Mean makespan (min) | Mean tardiness (min) | "
            "Mean workload range (bp) | Mean modelled cost (paise) |"
        ),
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in tradeoff:
        lines.append(
            (
                "| {method} | {accepted_rows} | {makespan:.2f} | {tardiness:.2f} | "
                "{workload:.2f} | {cost:.2f} |"
            ).format(
                method=row["method"],
                accepted_rows=row["accepted_rows"],
                makespan=float(row["mean_makespan_minutes"]),
                tardiness=float(row["mean_total_tardiness_minutes"]),
                workload=float(row["mean_workload_range_bp"]),
                cost=float(row["mean_estimated_cost_paise"]),
            )
        )
    lines.extend(
        [
            "",
            (
                "Generated from accepted rows only. Values are simulated under the committed "
                "configuration and are not industrial measurements."
            ),
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(
    inputs: Sequence[Path],
    deterministic_input: Path,
    stochastic_input: Path,
    repair_input: Path,
    output: Path,
    *,
    force: bool,
) -> int:
    if output.exists() and any(output.iterdir()) and not force:
        raise FileExistsError("Output directory exists; use --force explicitly.")
    output.mkdir(parents=True, exist_ok=True)
    all_rows = _read_rows(inputs)
    deterministic_rows = _read_rows((deterministic_input,))
    stochastic_rows = _read_rows((stochastic_input,))
    repair_rows = _read_rows((repair_input,))

    method_summary = _method_summary(all_rows)
    confidence_intervals = _confidence_intervals(all_rows)
    gaps = _deterministic_gaps(deterministic_rows, stochastic_rows)
    gap_summary = _gap_summary(gaps)
    tests = _paired_tests(stochastic_rows)
    tradeoff = _tradeoff(stochastic_rows)
    repair_summary, repair_comparison = _repair_outputs(repair_rows)

    method_fields = list(method_summary[0]) if method_summary else ()
    ci_fields = list(confidence_intervals[0]) if confidence_intervals else ()
    gap_fields = list(gaps[0]) if gaps else ()
    gap_summary_fields = list(gap_summary[0]) if gap_summary else ()
    test_fields = list(tests[0]) if tests else ()
    tradeoff_fields = list(tradeoff[0]) if tradeoff else ()
    repair_summary_fields = list(repair_summary[0]) if repair_summary else ()
    repair_comparison_fields = list(repair_comparison[0]) if repair_comparison else ()
    _write_csv(output / "method_summary.csv", method_summary, method_fields)
    _write_csv(output / "confidence_intervals.csv", confidence_intervals, ci_fields)
    _write_csv(output / "deterministic_stochastic_gap.csv", gaps, gap_fields)
    _write_csv(
        output / "deterministic_stochastic_gap_summary.csv",
        gap_summary,
        gap_summary_fields,
    )
    _write_csv(output / "statistical_tests.csv", tests, test_fields)
    _write_csv(output / "tradeoff_scatter.csv", tradeoff, tradeoff_fields)
    _write_csv(output / "repair_summary.csv", repair_summary, repair_summary_fields)
    _write_csv(output / "repair_comparison.csv", repair_comparison, repair_comparison_fields)
    (output / "method_tradeoff.svg").write_text(_scatter_svg(tradeoff), encoding="utf-8")
    makespan_gaps = [
        {"method": row["method"], "mean_gap": row["mean"]}
        for row in gap_summary
        if row["metric"] == "makespan_minutes"
    ]
    (output / "deterministic_stochastic_gap.svg").write_text(
        _bar_svg(
            "Mean stochastic minus deterministic makespan",
            makespan_gaps,
            "method",
            (("mean_gap", "Mean makespan gap (minutes)", "#176b73"),),
        ),
        encoding="utf-8",
    )
    (output / "local_vs_full_repair.svg").write_text(
        _bar_svg(
            "Schedule movement after disruption",
            repair_comparison,
            "scenario_id",
            (
                ("local_start_shift_minutes", "Local repair", "#9b3d24"),
                ("full_start_shift_minutes", "Full future", "#176b73"),
            ),
        ),
        encoding="utf-8",
    )
    _write_generated_table(output / "generated_method_table.md", tradeoff)

    output_files = sorted(
        path for path in output.iterdir() if path.name != "analysis_manifest.json"
    )
    manifest = {
        "schemaVersion": "1.0",
        "status": "COMPLETE",
        "inputs": {
            f"{path.parent.name}/{path.name}": _hash_file(path)
            for path in sorted(set(inputs) | {deterministic_input, stochastic_input, repair_input})
        },
        "outputs": {path.name: _hash_file(path) for path in output_files},
        "analysis": {
            "confidenceIntervals": "Two-sided 95% Student-t intervals for means.",
            "pairedTests": (
                "Paired t for at least eight matched rows with absolute adjusted skewness no "
                "greater than one; otherwise Wilcoxon signed-rank with normal approximation. "
                "Difference is BALANCED_CP_SAT minus comparator."
            ),
            "multipleComparisons": "Holm adjustment within each metric family.",
            "effectSize": "Cohen dz for paired t; rank-biserial for Wilcoxon.",
            "assumptions": (
                "The skewness rule is a transparent distribution screen, not proof of normality. "
                "Report effect sizes and confidence intervals, not p-values alone."
            ),
        },
        "rowCounts": {
            "allMethodRows": len(all_rows),
            "deterministicRows": len(deterministic_rows),
            "stochasticRows": len(stochastic_rows),
            "repairRows": len(repair_rows),
        },
    }
    (output / "analysis_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(output_files) + 1} analysis artifacts to {output}", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, action="append", required=True)
    parser.add_argument("--deterministic-input", type=Path, required=True)
    parser.add_argument("--stochastic-input", type=Path, required=True)
    parser.add_argument("--repair-input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    return analyze(
        tuple(path.resolve() for path in args.input),
        args.deterministic_input.resolve(),
        args.stochastic_input.resolve(),
        args.repair_input.resolve(),
        args.output.resolve(),
        force=args.force,
    )


if __name__ == "__main__":
    raise SystemExit(main())
