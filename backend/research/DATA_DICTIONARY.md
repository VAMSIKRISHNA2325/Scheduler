# Experiment result data dictionary

Each `results.csv` row is one method–scenario–replication observation. Integer time values are
minutes from the problem planning start, rates are basis points, money is modelled integer paise and
blank KPI cells mean the method did not return an accepted schedule.

- Identity/provenance: `experiment_id`, `scenario_id`, `method`, `objective_mode`, `repair_policy`,
  `replication`, `seed`, `service_version`, `ortools_version`, `simpy_version`, `git_sha`.
- Factors: `order_load`, `due_tightness`, `processing_cv`, `breakdown_duration`,
  `worker_availability`.
- Solver: `solver_status`, `solver_time_ms`, `objective_value`, `error_code`, `error_message`.
- Same-schedule deterministic reference: `planned_makespan_minutes`,
  `planned_total_tardiness_minutes`, `planned_on_time_rate_bp`, `planned_overtime_minutes`,
  `planned_workload_range_bp`, `planned_risk_exposure_excess` and
  `planned_estimated_cost_paise`.
- KPIs: `makespan_minutes`, `total_tardiness_minutes`, `on_time_rate_bp`, `overtime_minutes`,
  `workload_range_bp`, `risk_exposure_excess`, `machine_changes`, `worker_changes`,
  `start_shift_minutes`, `estimated_cost_paise`, `simulation_runtime_ms`.

Rows are paired by `scenario_id` and `seed`. The manifest records the exact configuration hash and
software versions. These are simulated outputs under stated assumptions, not industrial measurements.

`processing_cv` is the configured processing-time coefficient of variation in basis points. The
selected deterministic and triangular configurations use the same base seed, scenario order,
single-worker CP-SAT search and replication indices. `deterministic_stochastic_gap.csv` uses the
planned fields recorded beside each stochastic replication, so the gap always compares a simulation
with the exact accepted schedule it simulated. The separately generated deterministic configuration
is the second level of the selected design and provides a reproducibility cross-check; it is not used
as a substitute schedule in the gap arithmetic.

## Repair result rows

Each `repair/repair_results.csv` row is one recovery strategy for one disruption snapshot:

- identity/factors: `experiment_id`, `scenario_id`, `disruption_type`, `repair_policy`,
  `source_order_load`, `recovery_order_load`;
- solve evidence: `solver_status`, `solver_time_ms`, `recommended_policy`,
  `comparable_objective`, version and Git fields;
- production KPIs: makespan, tardiness, on-time rate, exact overtime, workload range, exposure;
- stability KPIs: changed/machine-changed/worker-changed operations, absolute start-shift minutes
  and unrelated changes;
- failure fields: `error_code` and bounded `error_message`.

The local and full rows for a scenario are generated independently from the same immutable EDD
source schedule and disruption. Recommendation is the production comparison rule with the committed
1,000-basis-point tolerance; it is not a general claim that one repair policy is superior.

## Generated analysis artifacts

- `method_summary.csv`: feasibility/status distribution and KPI mean, standard deviation and 95%
  Student-t interval per experiment/method;
- `confidence_intervals.csv`: per-scenario/method/metric descriptive interval;
- `deterministic_stochastic_gap.csv`: one matched difference per scenario/method/replication/metric;
- `deterministic_stochastic_gap_summary.csv`: count, mean, dispersion, range, median and interval for
  those differences;
- `tradeoff_scatter.csv`: accepted selected-stochastic method means used by the SVG scatter;
- `statistical_tests.csv`: BALANCED CP-SAT minus comparator paired differences. A paired t-test is
  selected for at least eight pairs when absolute adjusted skewness is at most one; otherwise the
  script uses a Wilcoxon signed-rank normal approximation. Holm-adjusted p-values and Cohen `dz` or
  rank-biserial effect sizes are included;
- `repair_summary.csv` and `repair_comparison.csv`: aggregate and scenario-paired local/full evidence;
- `analysis_manifest.json`: SHA-256 for every input/output plus row counts and method assumptions.

Blank KPI cells always mean unavailable/not accepted; they are never coerced to zero. Percentages are
emitted only where the deterministic denominator is non-zero.
