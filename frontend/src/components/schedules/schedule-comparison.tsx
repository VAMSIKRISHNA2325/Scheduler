"use client";

import { AlertTriangle, ArrowLeft, Printer } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/feedback/empty-state";

import { ScheduleComparisonTimeline } from "./comparison-timeline";
import {
  comparisonStatements,
  formatBasisPoints,
  formatMinutes,
  formatPaise,
  labelAlgorithm,
  operationDifferences,
  type ScheduleComparisonData,
  type ScheduleDetail,
  type ScheduleLabels,
  type ScheduleMetrics,
} from "./schedule-model";
import { TradeoffScatter } from "./tradeoff-scatter";

const metrics: Array<{
  format: (value: number | null | undefined) => string;
  key: keyof ScheduleMetrics;
  label: string;
}> = [
  { key: "makespanMinutes", label: "Makespan", format: formatMinutes },
  { key: "onTimeRateBp", label: "On-time rate", format: formatBasisPoints },
  { key: "totalTardinessMinutes", label: "Total tardiness", format: formatMinutes },
  { key: "totalSetupMinutes", label: "Setup", format: formatMinutes },
  { key: "totalExactOvertimeMinutes", label: "Exact overtime", format: formatMinutes },
  { key: "workloadRangeBp", label: "Workload range", format: formatBasisPoints },
  {
    key: "totalExposureExcess",
    label: "Risk exposure excess",
    format: (value) => String(value ?? "—"),
  },
  { key: "totalEstimatedCostPaise", label: "Estimated cost", format: formatPaise },
];

function deltaText(key: keyof ScheduleMetrics, value: number | null | undefined): string {
  if (value === null || value === undefined) return "no delta";
  const prefix = value > 0 ? "+" : "";
  if (key === "onTimeRateBp" || key === "workloadRangeBp")
    return `${prefix}${(value / 100).toFixed(1)} pp`;
  if (key === "totalEstimatedCostPaise") return `${prefix}${formatPaise(value)}`;
  if (
    [
      "makespanMinutes",
      "totalTardinessMinutes",
      "totalSetupMinutes",
      "totalExactOvertimeMinutes",
    ].includes(key)
  )
    return `${prefix}${value}m`;
  return `${prefix}${value}`;
}

export function ScheduleComparisonView({
  comparison,
  details,
  labels,
  timezone,
}: {
  comparison: ScheduleComparisonData;
  details: ScheduleDetail[];
  labels: ScheduleLabels;
  timezone: string;
}) {
  const reference = details.find((run) => run.id === comparison.referenceRunId) ?? details[0];
  if (!reference) return null;
  const differences = operationDifferences(
    reference,
    details.filter((run) => run.id !== reference.id),
  );
  const snapshotMismatch = new Set(details.map((run) => run.inputHash)).size > 1;
  return (
    <>
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Measured trade-offs · reference-relative deltas</p>
          <h1>Schedule comparison</h1>
          <p>
            {details.length} persisted runs. {reference.name} is the reference.
          </p>
        </div>
        <div className="heading-actions">
          <Link className="secondary-button" href="/schedules">
            <ArrowLeft aria-hidden="true" /> Schedules
          </Link>
          <button className="secondary-button" onClick={() => window.print()} type="button">
            <Printer aria-hidden="true" /> Print
          </button>
        </div>
      </header>
      {snapshotMismatch ? (
        <section className="snapshot-warning" role="alert">
          <AlertTriangle aria-hidden="true" />
          <div>
            <strong>Problem snapshots differ</strong>
            <p>
              These runs do not share one input hash. Observed differences may reflect scope or
              master-data snapshots as well as the scheduling method.
            </p>
          </div>
        </section>
      ) : (
        <section className="snapshot-notice">
          <span className="snapshot-icon" aria-hidden="true">
            #
          </span>
          <div>
            <strong>Comparable input snapshot</strong>
            <p>All selected runs share input hash {reference.inputHash.slice(0, 16)}…</p>
          </div>
        </section>
      )}

      <section className="panel data-table-wrap">
        <div className="panel-heading">
          <div>
            <p className="page-kicker">Absolute metrics + deltas</p>
            <h2>Performance table</h2>
          </div>
        </div>
        <table className="data-table comparison-table">
          <thead>
            <tr>
              <th scope="col">Metric</th>
              {comparison.runs.map((run) => (
                <th key={run.id} scope="col">
                  <Link className="table-link" href={`/schedules/${run.id}`}>
                    {run.name}
                  </Link>
                  <small className="table-secondary">
                    {labelAlgorithm(run.algorithm)}
                    {run.id === reference.id ? " · reference" : ""}
                  </small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map((metric) => (
              <tr key={metric.key}>
                <th scope="row">{metric.label}</th>
                {comparison.runs.map((run) => {
                  const value = run.metrics?.[metric.key];
                  const delta = comparison.metricDeltas[run.id]?.[metric.key];
                  return (
                    <td key={run.id}>
                      <strong>{typeof value === "number" ? metric.format(value) : "—"}</strong>
                      <small className="table-secondary">
                        {run.id === reference.id ? "reference" : deltaText(metric.key, delta)}
                      </small>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <div className="comparison-grid">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <p className="page-kicker">Three-way trade-off</p>
              <h2>Cost, delivery, overtime</h2>
            </div>
          </div>
          <TradeoffScatter runs={comparison.runs} />
          <p className="chart-alternative">
            The performance table above contains the exact data represented in this chart.
          </p>
        </section>
        <section className="panel comparison-findings">
          <div className="panel-heading">
            <div>
              <p className="page-kicker">Deterministic statements</p>
              <h2>Measured extrema</h2>
            </div>
          </div>
          <ul>
            {comparisonStatements(comparison.runs).map((statement) => (
              <li key={statement}>{statement}</li>
            ))}
          </ul>
          <p>
            These statements report observed values only; they do not declare one schedule
            universally better.
          </p>
        </section>
      </div>

      <ScheduleComparisonTimeline
        details={details}
        labels={labels}
        reference={reference}
        timezone={timezone}
      />

      <section className="panel data-table-wrap">
        <div className="panel-heading">
          <div>
            <p className="page-kicker">Reference-relative assignment changes</p>
            <h2>Operation differences</h2>
          </div>
          <span className="data-chip">{differences.length} changes</span>
        </div>
        {differences.length ? (
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Compared run</th>
                <th scope="col">Order / operation</th>
                <th scope="col">Reference assignment</th>
                <th scope="col">Compared assignment</th>
                <th scope="col">Shift / change</th>
              </tr>
            </thead>
            <tbody>
              {differences.map((difference, index) => {
                const run = details.find((item) => item.id === difference.runId);
                const operation =
                  run?.operations.find((item) => item.operationId === difference.operationId) ??
                  reference.operations.find((item) => item.operationId === difference.operationId);
                return (
                  <tr key={`${difference.runId}-${difference.operationId}-${index}`}>
                    <td>{run?.name ?? difference.runId}</td>
                    <td>
                      {operation ? (labels.orders[operation.orderId] ?? operation.orderId) : "—"}
                      <small className="table-secondary">{difference.operationId}</small>
                    </td>
                    <td>
                      {difference.before ? (
                        <>
                          {labels.machines[difference.before.machineId] ??
                            difference.before.machineId}
                          <small className="table-secondary">
                            {labels.workers[difference.before.workerId] ??
                              difference.before.workerId}
                            {` · ${difference.before.start}–${difference.before.end}m`}
                          </small>
                        </>
                      ) : (
                        "Not present"
                      )}
                    </td>
                    <td>
                      {difference.after ? (
                        <>
                          {labels.machines[difference.after.machineId] ??
                            difference.after.machineId}
                          <small className="table-secondary">
                            {labels.workers[difference.after.workerId] ?? difference.after.workerId}
                            {` · ${difference.after.start}–${difference.after.end}m`}
                          </small>
                        </>
                      ) : (
                        "Not present"
                      )}
                    </td>
                    <td>
                      {difference.change}
                      {difference.after?.reasonCodes?.length ? (
                        <small className="table-secondary">
                          {difference.after.reasonCodes.join(", ").replaceAll("_", " ")}
                        </small>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <EmptyState
            description="Machine, worker, and start-minute assignments match the reference for common operations."
            title="No assignment differences."
          />
        )}
      </section>
    </>
  );
}
