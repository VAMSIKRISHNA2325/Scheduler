# 07 — Stochastic Simulation, Experimental Design and Statistical Analysis

## 1. Purpose

The deterministic scheduler predicts a plan using nominal durations and known calendars. The simulation evaluates how that plan performs when actual processing times vary and disruptions occur. Simulation must not alter the stored deterministic schedule. It creates a separate immutable simulation run linked to the schedule.

## 2. Interactive versus research simulation

### Interactive simulation

- initiated from the web application;
- maximum 10 replications;
- maximum 200 operations;
- returns within the Vercel function limit;
- intended for demonstration and scenario exploration.

### Research experiment runner

- command-line Python script;
- can run many scenarios and replications locally or in a controlled compute environment;
- writes tidy CSV/Parquet results outside the production database;
- records configuration, seed, versions and Git SHA;
- produces summary tables and figures for the major-project report.

Do not run a large factorial design inside one web request.

## 3. Simulation input

Required:

- accepted deterministic schedule;
- problem snapshot;
- simulation configuration;
- base seed;
- number of replications.

Configuration:

```json
{
  "processingDistribution": "DETERMINISTIC|TRIANGULAR|LOGNORMAL",
  "processingCvBp": 1500,
  "triangularMinFactorBp": 8000,
  "triangularModeFactorBp": 10000,
  "triangularMaxFactorBp": 13000,
  "reworkProbabilityBp": 200,
  "reworkDurationFactorBp": 5000,
  "fixedDisruptions": [],
  "stochasticBreakdowns": {
    "enabled": false,
    "machineParameters": []
  },
  "executionPolicy": "FOLLOW_PLANNED_RESOURCE_ASSIGNMENT"
}
```

## 4. Randomness and reproducibility

- Require a 32-bit base seed.
- Replication `i` uses a deterministic derived seed, for example `SeedSequence([base_seed, i])`.
- Separate random streams for processing, breakdown and rework when practical.
- Store all derived seeds or sufficient generation logic.
- Same service version, input and seed must reproduce the same result within library guarantees.

## 5. Processing-time distributions

### Deterministic

Actual processing equals nominal processing.

### Triangular

For nominal processing `p`:

- minimum `0.8p` by default;
- mode `p`;
- maximum `1.3p`;
- round to at least one minute.

Factors are configurable in basis points.

### Lognormal

Use nominal time as desired mean and configured coefficient of variation. Derive lognormal parameters correctly:

```text
sigma² = ln(1 + CV²)
mu = ln(mean) - sigma² / 2
```

Round sampled time to at least one minute.

Setup may remain deterministic in the first release or use the same factor under an explicit option. Do not silently vary setup.

## 6. Execution model

Use SimPy or an equivalent event engine, with one capacity-one resource per machine and worker.

For each operation:

1. wait until order release and material-ready time;
2. wait until predecessor completes;
3. wait until planned start if the policy follows the published schedule;
4. request assigned machine and worker;
5. respect calendar availability and fixed disruptions;
6. sample processing duration;
7. hold resources for setup plus sampled processing;
8. record actual start/end, waiting, delays and disruption overlap;
9. release resources;
10. evaluate optional rework.

Tie-breaking should be deterministic for equal event times.

## 7. Calendar and downtime approximation

The required first-release simulation may use precomputed availability and downtime intervals.

When an operation would cross an unavailable machine interval:

- pause effective processing until the interval ends;
- document whether the worker remains reserved or is released;
- use one consistent policy across methods.

Preferred first-release policy for simpler reproducibility:

- machine and worker remain associated with the operation during an interruption;
- calendar/downtime duration extends the actual end;
- this conservative assumption is labelled in simulation results.

Advanced worker release and reassignment during repair is future work.

## 8. Fixed disruptions

Simulation must support the same required disruption types:

- machine breakdown interval;
- worker absence interval;
- material delay;
- urgent-order arrival.

For evaluating a repaired schedule, use the repaired schedule's problem snapshot. Do not reapply the same disruption twice.

## 9. Stochastic machine breakdowns

Optional after fixed-disruption simulation passes:

For each machine configuration:

- time to failure distribution, initially exponential using MTBF;
- repair duration distribution, initially lognormal or triangular using MTTR assumptions;
- generate non-overlapping downtime intervals within horizon;
- store generated intervals in each replication output.

The application must clearly distinguish assumed MTBF/MTTR from observed industrial data.

## 10. Rework model

At operation completion, sample rework according to configured probability.

First-release rework policy:

- create an additional processing requirement on the same operation resource assignment;
- duration equals nominal processing × rework factor;
- it occurs before the next operation can start;
- record rework minutes and count.

This is a simulation effect. Production rescheduling rework insertion is a separate feature.

## 11. Simulation output per replication

- actual operation start/end;
- resource waiting time;
- calendar/downtime delay;
- sampled setup/processing values;
- rework count/minutes;
- order completion and tardiness;
- makespan;
- on-time rate;
- machine and worker busy time;
- overtime overlap;
- cost estimate;
- generated disruptions;
- seed;
- runtime.

## 12. Summary statistics

For each KPI return:

- replication count;
- mean;
- standard deviation;
- minimum;
- maximum;
- median where useful;
- 95% confidence interval for the mean.

For `n > 1`, use the Student-t interval:

`mean ± t_(0.975,n-1) × standard_error`

For one replication, confidence interval is null and a warning is returned.

## 13. Planned versus simulated comparison

Show:

- deterministic planned KPI;
- simulated mean;
- absolute difference;
- percentage difference when planned value is non-zero;
- confidence interval;
- scenario assumptions.

Example interpretation is deterministic:

> Under the configured triangular processing-time variation, mean tardiness was 84 minutes above the deterministic plan across five replications. The result is simulated and depends on the stated assumptions.

## 14. Research experimental design

Required methods:

1. FCFS;
2. SPT;
3. EDD;
4. Critical Ratio;
5. machine-focused CP-SAT;
6. balanced human-centric CP-SAT;
7. worker-focused CP-SAT;
8. local repair and full reschedule for disruption experiments.

Suggested factors:

| Factor | Levels |
|---|---|
| Order load | 20, 30, 40 orders |
| Due-date tightness | loose, medium, tight |
| Processing variability | 0%, 10%, 20% CV |
| Machine breakdown duration | 0, 60, 120 minutes |
| Worker availability | 100%, 90%, 80% |
| Urgent-order arrival | absent, present |
| Objective mode | machine, balanced, worker |
| Repair policy | local, freeze-window, full |

A full Cartesian design may be too large. Codex must provide configurable fractional or selected scenarios and document the chosen design.

## 15. Scenario generation

Create deterministic scenario fixtures from a base factory dataset.

### Due-date tightness

Let `P_i` be estimated routing duration and `R_i` release. Generate due date using a controlled allowance factor, for example:

- tight: `R_i + 1.2 × P_i + queue allowance`;
- medium: `R_i + 1.8 × P_i + queue allowance`;
- loose: `R_i + 2.5 × P_i + queue allowance`.

Exact formulas must be recorded and not changed between methods.

### Order load

Use seeded sampling from product mix, preserving reproducibility.

### Worker availability

Remove selected availability intervals using seeded worker selection; preserve skill feasibility when designing non-infeasible scenarios unless infeasibility is the subject.

## 16. Pairing and fairness

For a method comparison:

- use the identical problem snapshot;
- use the identical stochastic replication seeds;
- use identical simulation assumptions;
- use equal solver time limits for comparable optimisers;
- record whether a solver returned optimal or only feasible;
- do not discard infeasible or no-solution results without reporting them.

This pairing reduces random noise and supports paired statistical tests.

## 17. Tidy result format

Each row represents one method-scenario-replication combination:

```text
experiment_id
scenario_id
method
objective_mode
repair_policy
replication
seed
order_load
due_tightness
processing_cv
breakdown_duration
worker_availability
solver_status
solver_time_ms
objective_value
makespan_minutes
total_tardiness_minutes
on_time_rate_bp
overtime_minutes
workload_range_bp
risk_exposure_excess
machine_changes
worker_changes
start_shift_minutes
estimated_cost_paise
simulation_runtime_ms
service_version
ortools_version
git_sha
```

## 18. Statistical analysis

### Descriptive analysis

For every method and scenario:

- count;
- mean;
- standard deviation;
- confidence interval;
- median and interquartile range when skewed;
- feasibility rate;
- optimality status distribution.

### Paired comparison

For two methods evaluated on the same scenario/seed:

- calculate paired differences;
- inspect distribution;
- use paired t-test when assumptions are reasonable;
- otherwise use Wilcoxon signed-rank test;
- report effect size and confidence interval, not p-value alone.

### Multiple methods/factors

Use ANOVA or a suitable regression/mixed model when assumptions are checked. If assumptions fail, use robust/non-parametric alternatives. Statsmodels scripts should save model specifications and diagnostics.

### Multiple comparisons

Use Holm correction when conducting many pairwise tests.

### Report wording

Never write “proved superior” from one small simulation. Use language such as:

- “was associated with”;
- “showed a lower mean under the tested scenarios”;
- “the confidence interval did/did not exclude zero”;
- “results depend on model assumptions.”

## 19. Core research outputs

Generate:

- method KPI summary CSV;
- local versus full repair summary;
- deterministic versus stochastic gap summary;
- trade-off scatter data;
- confidence-interval data;
- statistical test table;
- reproducibility manifest;
- publication-quality figures created by scripts;
- a data dictionary.

## 20. Experiment runner CLI

Example interface:

```bash
python scripts/run_experiments.py \
  --config ../../research/experiment-configs/main.yaml \
  --output ../../research/results/main-run \
  --resume
```

Required features:

- validates YAML config;
- creates run manifest;
- supports resume without duplicating completed combinations;
- writes incremental results safely;
- logs progress;
- catches and records method failures;
- never overwrites an existing result directory without `--force`;
- writes software versions and Git SHA;
- supports a small `--smoke` mode.

## 21. Simulation tests

- deterministic simulation equals planned duration when no queue or disruption is present;
- fixed seed reproducibility;
- different seeds can produce different samples;
- triangular samples remain within configured bounds;
- lognormal samples remain positive;
- fixed breakdown cannot reduce operation end time;
- material delay is enforced;
- rework increases or preserves completion time;
- confidence interval handling for 1 and multiple replications;
- paired scenario generator produces identical inputs across methods;
- result schema contains all provenance fields.
