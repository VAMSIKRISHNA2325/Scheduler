"use client";

import { Check, Clipboard, FlaskConical, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import { ApiError } from "@/lib/api/errors";
import type { components } from "@/lib/api/generated/schema";
import { apiRequestWithSession } from "@/lib/api/session-client";
import {
  displayDiagnostic,
  formatBasisPoints,
  formatMinutes,
  formatPaise,
  labelAlgorithm,
  type ApiEnvelope,
  type ScheduleRun,
} from "@/components/schedules/schedule-model";

import { PlannedSimulationChart } from "./planned-simulation-chart";

type PersistedSimulation = components["schemas"]["PersistedSimulation"];
type ProcessingDistribution = components["schemas"]["ProcessingDistribution"];

const metricLabels: Record<string, string> = {
  estimatedCostPaise: "Estimated cost",
  exactOvertimeMinutes: "Exact overtime",
  makespanMinutes: "Makespan",
  onTimeRateBp: "On-time rate",
  totalTardinessMinutes: "Total tardiness",
};

function metricValue(key: string, value: number | null | undefined): string {
  if (key === "estimatedCostPaise") return formatPaise(value);
  if (key === "onTimeRateBp") return formatBasisPoints(value);
  return formatMinutes(value);
}

export function SimulationWorkspace({
  canManage,
  factoryId,
  initialScheduleId,
  machines,
  runs,
}: {
  canManage: boolean;
  factoryId: string;
  initialScheduleId?: string;
  machines: Array<{ id: string; label: string }>;
  runs: ScheduleRun[];
}) {
  const feasible = runs.filter((run) => run.status === "FEASIBLE" || run.status === "OPTIMAL");
  const initial = feasible.some((run) => run.id === initialScheduleId)
    ? initialScheduleId
    : feasible[0]?.id;
  const [baseSeed, setBaseSeed] = useState(12345);
  const [copied, setCopied] = useState(false);
  const [distribution, setDistribution] = useState<ProcessingDistribution>("TRIANGULAR");
  const [error, setError] = useState<string | null>(null);
  const [fixedBreakdown, setFixedBreakdown] = useState(false);
  const [breakdownStart, setBreakdownStart] = useState(120);
  const [breakdownEnd, setBreakdownEnd] = useState(180);
  const [includeDetails, setIncludeDetails] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [machineId, setMachineId] = useState(machines[0]?.id ?? "");
  const [processingCv, setProcessingCv] = useState(15);
  const [replications, setReplications] = useState(5);
  const [result, setResult] = useState<PersistedSimulation | null>(null);
  const [reworkDuration, setReworkDuration] = useState(50);
  const [reworkProbability, setReworkProbability] = useState(2);
  const [scenarioName, setScenarioName] = useState("Triangular processing variability");
  const [scheduleId, setScheduleId] = useState(initial ?? "");
  const [triangularMaximum, setTriangularMaximum] = useState(130);
  const [triangularMinimum, setTriangularMinimum] = useState(80);
  const [triangularMode, setTriangularMode] = useState(100);

  async function runSimulation() {
    setError(null);
    setResult(null);
    if (fixedBreakdown && breakdownEnd <= breakdownStart) {
      setError("Fixed breakdown end must be after its start.");
      return;
    }
    setIsRunning(true);
    try {
      const fixedDisruptions = fixedBreakdown
        ? [
            {
              endMinute: breakdownEnd,
              id: crypto.randomUUID(),
              interruptionPolicy: "UNAFFECTED" as const,
              machineId,
              startMinute: breakdownStart,
              type: "MACHINE_BREAKDOWN" as const,
            },
          ]
        : [];
      const response = await apiRequestWithSession<ApiEnvelope<PersistedSimulation>>(
        `factories/${factoryId}/schedules/${scheduleId}/simulations`,
        {
          body: {
            configuration: {
              baseSeed,
              executionPolicy: "FOLLOW_PLANNED_RESOURCE_ASSIGNMENT",
              fixedDisruptions,
              processingCvBp: Math.round(processingCv * 100),
              processingDistribution: distribution,
              replications,
              reworkDurationFactorBp: Math.round(reworkDuration * 100),
              reworkProbabilityBp: Math.round(reworkProbability * 100),
              schemaVersion: "1.0",
              triangularMaxFactorBp: Math.round(triangularMaximum * 100),
              triangularMinFactorBp: Math.round(triangularMinimum * 100),
              triangularModeFactorBp: Math.round(triangularMode * 100),
            },
            includeReplicationDetails: includeDetails,
            scenarioName,
          },
          idempotencyKey: crypto.randomUUID(),
          method: "POST",
          timeoutMs: 90_000,
        },
      );
      setResult(response.data);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Simulation execution failed.");
    } finally {
      setIsRunning(false);
    }
  }

  const simulation = result?.result;
  return (
    <div className="simulation-layout">
      <section className="panel simulation-form">
        <div className="panel-heading">
          <div>
            <p className="page-kicker">Bounded interactive experiment</p>
            <h2>Simulation configuration</h2>
          </div>
          <span className="data-chip">1–10 replications</span>
        </div>
        <div className="simulation-form-body">
          <label className="form-field">
            Accepted schedule
            <select
              aria-label="Simulation schedule"
              disabled={feasible.length === 0}
              value={scheduleId}
              onChange={(event) => setScheduleId(event.target.value)}
            >
              {feasible.length === 0 ? (
                <option value="">No feasible or optimal schedule yet</option>
              ) : (
                feasible.map((run) => (
                  <option key={run.id} value={run.id}>
                    {run.name} / {labelAlgorithm(run.algorithm)}
                  </option>
                ))
              )}
            </select>
            {feasible.length === 0 ? (
              <small className="field-help">
                Run a baseline or CP-SAT schedule that reaches FEASIBLE or OPTIMAL first.
              </small>
            ) : null}
          </label>
          <label className="form-field">
            Scenario name
            <input
              aria-label="Scenario name"
              maxLength={160}
              value={scenarioName}
              onChange={(event) => setScenarioName(event.target.value)}
            />
          </label>
          <div className="form-grid">
            <label className="form-field">
              Processing distribution
              <select
                aria-label="Processing distribution"
                value={distribution}
                onChange={(event) => setDistribution(event.target.value as ProcessingDistribution)}
              >
                <option value="DETERMINISTIC">Deterministic</option>
                <option value="TRIANGULAR">Triangular</option>
                <option value="LOGNORMAL">Lognormal</option>
              </select>
            </label>
            <label className="form-field">
              Replications
              <input
                aria-label="Replications"
                min={1}
                max={10}
                type="number"
                value={replications}
                onChange={(event) => setReplications(event.target.valueAsNumber)}
              />
            </label>
            <label className="form-field">
              Base seed
              <input
                aria-label="Base seed"
                min={0}
                max={2147483647}
                type="number"
                value={baseSeed}
                onChange={(event) => setBaseSeed(event.target.valueAsNumber)}
              />
            </label>
            <label className="form-field">
              Processing CV (%)
              <input
                aria-label="Processing coefficient of variation percent"
                min={1}
                max={100}
                type="number"
                value={processingCv}
                onChange={(event) => setProcessingCv(event.target.valueAsNumber)}
              />
            </label>
          </div>
          {distribution === "TRIANGULAR" ? (
            <div className="form-grid">
              <label className="form-field">
                Minimum factor (%)
                <input
                  aria-label="Triangular minimum factor percent"
                  min={1}
                  max={100}
                  type="number"
                  value={triangularMinimum}
                  onChange={(event) => setTriangularMinimum(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                Mode factor (%)
                <input
                  aria-label="Triangular mode factor percent"
                  min={1}
                  type="number"
                  value={triangularMode}
                  onChange={(event) => setTriangularMode(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                Maximum factor (%)
                <input
                  aria-label="Triangular maximum factor percent"
                  min={100}
                  type="number"
                  value={triangularMaximum}
                  onChange={(event) => setTriangularMaximum(event.target.valueAsNumber)}
                />
              </label>
            </div>
          ) : null}
          <div className="form-grid">
            <label className="form-field">
              Rework probability (%)
              <input
                aria-label="Rework probability percent"
                min={0}
                max={100}
                step="0.1"
                type="number"
                value={reworkProbability}
                onChange={(event) => setReworkProbability(event.target.valueAsNumber)}
              />
            </label>
            <label className="form-field">
              Rework duration factor (%)
              <input
                aria-label="Rework duration factor percent"
                min={1}
                type="number"
                value={reworkDuration}
                onChange={(event) => setReworkDuration(event.target.valueAsNumber)}
              />
            </label>
          </div>
          <label className="checkbox-row">
            <input
              checked={fixedBreakdown}
              onChange={(event) => setFixedBreakdown(event.target.checked)}
              type="checkbox"
            />
            Include a fixed machine breakdown
          </label>
          {fixedBreakdown ? (
            <div className="form-grid">
              <label className="form-field">
                Machine
                <select
                  aria-label="Simulation breakdown machine"
                  value={machineId}
                  onChange={(event) => setMachineId(event.target.value)}
                >
                  {machines.map((machine) => (
                    <option key={machine.id} value={machine.id}>
                      {machine.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="form-field">
                Start minute
                <input
                  aria-label="Simulation breakdown start"
                  min={0}
                  type="number"
                  value={breakdownStart}
                  onChange={(event) => setBreakdownStart(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                End minute
                <input
                  aria-label="Simulation breakdown end"
                  min={1}
                  type="number"
                  value={breakdownEnd}
                  onChange={(event) => setBreakdownEnd(event.target.valueAsNumber)}
                />
              </label>
            </div>
          ) : null}
          <label className="checkbox-row">
            <input
              checked={includeDetails}
              onChange={(event) => setIncludeDetails(event.target.checked)}
              type="checkbox"
            />
            Retain bounded replication details
          </label>
          <p className="assumption-note">
            Execution policy: planned machine and worker remain associated while calendar or fixed
            downtime extends work. These are configured model assumptions, not observed factory
            results.
          </p>
          {error ? (
            <p className="form-status form-status-error" role="alert">
              {error}
            </p>
          ) : null}
          <button
            className="primary-button"
            disabled={
              isRunning ||
              !canManage ||
              !scheduleId ||
              !scenarioName.trim() ||
              replications < 1 ||
              replications > 10
            }
            onClick={runSimulation}
            type="button"
          >
            {isRunning ? (
              <LoaderCircle aria-hidden="true" className="spin" />
            ) : (
              <FlaskConical aria-hidden="true" />
            )}
            {isRunning ? "Running simulation…" : "Run simulation"}
          </button>
          {!canManage ? (
            <p className="form-status">
              Viewer access is read-only; simulation execution is disabled.
            </p>
          ) : null}
        </div>
      </section>
      <section className="simulation-results" aria-live="polite">
        {isRunning ? (
          <div className="panel solve-state">
            <LoaderCircle aria-hidden="true" className="spin" />
            <div>
              <strong>SimPy execution in progress</strong>
              <p>The database connection is released while the bounded replications run.</p>
            </div>
          </div>
        ) : null}
        {simulation ? (
          <>
            <header className="simulation-result-heading">
              <div>
                <p className="page-kicker">Persisted stochastic evidence</p>
                <h2>{result.scenarioName}</h2>
                <p>
                  {simulation.replicationCount} replications · {simulation.engine}{" "}
                  {simulation.engineVersion}
                </p>
              </div>
              <Link className="secondary-button" href={`/schedules/${result.scheduleRunId}`}>
                Source schedule
              </Link>
            </header>
            <div className="panel simulation-seed">
              <div>
                <span>Base seed</span>
                <strong>{simulation.baseSeed}</strong>
                <small>{simulation.seedDerivation}</small>
              </div>
              <button
                className="secondary-button"
                onClick={async () => {
                  setBaseSeed(simulation.baseSeed);
                  try {
                    await navigator.clipboard.writeText(String(simulation.baseSeed));
                    setCopied(true);
                  } catch {
                    setError(
                      "The seed was reused in the form, but browser permission blocked clipboard copying.",
                    );
                  }
                }}
                type="button"
              >
                {copied ? <Check aria-hidden="true" /> : <Clipboard aria-hidden="true" />}
                {copied ? "Copied / reused" : "Copy and reuse seed"}
              </button>
            </div>
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <p className="page-kicker">Planned vs sampled execution</p>
                  <h3>Performance comparison</h3>
                </div>
              </div>
              <PlannedSimulationChart comparisons={simulation.plannedComparisons} />
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Metric</th>
                      <th scope="col">Planned</th>
                      <th scope="col">Mean</th>
                      <th scope="col">Absolute difference</th>
                      <th scope="col">Percentage difference</th>
                      <th scope="col">95% CI for mean</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(simulation.plannedComparisons)
                      .sort(([left], [right]) => left.localeCompare(right))
                      .map(([key, comparison]) => (
                        <tr key={key}>
                          <td>{metricLabels[key] ?? key}</td>
                          <td>{metricValue(key, comparison.plannedValue)}</td>
                          <td>{metricValue(key, comparison.simulatedMean)}</td>
                          <td>{metricValue(key, comparison.absoluteDifference)}</td>
                          <td>
                            {comparison.percentageDifference === null ||
                            comparison.percentageDifference === undefined
                              ? "Not defined (planned value is zero)"
                              : `${comparison.percentageDifference.toFixed(1)}%`}
                          </td>
                          <td>
                            {comparison.confidenceInterval95Low === null ||
                            comparison.confidenceInterval95Low === undefined
                              ? "Unavailable for one replication"
                              : `${metricValue(key, comparison.confidenceInterval95Low)} to ${metricValue(key, comparison.confidenceInterval95High)}`}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="panel data-table-wrap">
              <div className="panel-heading">
                <div>
                  <p className="page-kicker">Student-t summaries</p>
                  <h3>Replication statistics</h3>
                </div>
              </div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Metric</th>
                    <th scope="col">Count</th>
                    <th scope="col">Mean</th>
                    <th scope="col">Std dev</th>
                    <th scope="col">Minimum</th>
                    <th scope="col">Median</th>
                    <th scope="col">Maximum</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(simulation.summaries)
                    .sort(([left], [right]) => left.localeCompare(right))
                    .map(([key, summary]) => (
                      <tr key={key}>
                        <td>{metricLabels[key] ?? key}</td>
                        <td>{summary.count}</td>
                        <td>{metricValue(key, summary.mean)}</td>
                        <td>{metricValue(key, summary.standardDeviation)}</td>
                        <td>{metricValue(key, summary.minimum)}</td>
                        <td>{metricValue(key, summary.median)}</td>
                        <td>{metricValue(key, summary.maximum)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </section>
            <section className="panel data-table-wrap">
              <div className="panel-heading">
                <div>
                  <p className="page-kicker">Reproducible substreams</p>
                  <h3>Replication details</h3>
                </div>
              </div>
              {simulation.replications.length ? (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Replication</th>
                      <th scope="col">Derived seed</th>
                      <th scope="col">Processing / breakdown / rework</th>
                      <th scope="col">Makespan</th>
                      <th scope="col">Tardiness</th>
                      <th scope="col">Runtime</th>
                    </tr>
                  </thead>
                  <tbody>
                    {simulation.replications.map((replication) => (
                      <tr key={replication.replication}>
                        <td>{replication.replication + 1}</td>
                        <td className="code-value">{replication.seed}</td>
                        <td>
                          {replication.processingSeed} / {replication.breakdownSeed} /{" "}
                          {replication.reworkSeed}
                        </td>
                        <td>{formatMinutes(replication.metrics.makespanMinutes)}</td>
                        <td>{formatMinutes(replication.metrics.totalTardinessMinutes)}</td>
                        <td>{replication.runtimeMilliseconds} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <EmptyState
                  description="This result retained aggregate statistics only; rerun with bounded replication details enabled to inspect individual substreams."
                  title="No replication details were retained."
                />
              )}
            </section>
            <section className="panel assumptions-panel">
              <div>
                <p className="page-kicker">Scenario provenance</p>
                <h3>Assumptions and warnings</h3>
              </div>
              <ul>
                {simulation.assumptions.map((assumption) => (
                  <li key={assumption}>{assumption}</li>
                ))}
                {simulation.warnings.map((warning) => (
                  <li key={warning.code}>{displayDiagnostic(warning)}</li>
                ))}
              </ul>
            </section>
          </>
        ) : !isRunning ? (
          <EmptyState
            description="Choose a feasible schedule and bounded stochastic assumptions. Large factorial research remains an offline backend workflow."
            panel
            title="No simulation result yet."
          />
        ) : null}
      </section>
    </div>
  );
}
