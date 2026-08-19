"use client";

import {
  Download,
  FlaskConical,
  Printer,
  RadioTower,
  RefreshCw,
  TriangleAlert,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import { FormStatus } from "@/components/feedback/form-status";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiDownloadWithSession, apiRequestWithSession } from "@/lib/api/session-client";

import { GanttChart } from "./gantt-chart";
import {
  asRecord,
  displayDiagnostic,
  finalSuccessStatuses,
  formatBasisPoints,
  formatMinuteInTimezone,
  formatMinutes,
  formatPaise,
  labelAlgorithm,
  labelObjective,
  objectiveProvenance,
  scheduleTimelineMarkers,
  type ScheduleDetail,
  type ScheduleLabels,
} from "./schedule-model";
import { ScheduleStatusBadge } from "./status-badge";

const tabs = [
  "Machine Gantt",
  "Worker Gantt",
  "Operations",
  "Orders",
  "Workload",
  "Objective",
  "Warnings",
  "Provenance",
] as const;
type Tab = (typeof tabs)[number];

function entries(value: unknown): Array<[string, unknown]> {
  return Object.entries(asRecord(value) ?? {}).sort(([left], [right]) => left.localeCompare(right));
}

function kpi(label: string, value: string, note?: string) {
  return (
    <article className="kpi-card">
      <span>{label}</span>
      <strong>{value}</strong>
      {note ? <small>{note}</small> : null}
    </article>
  );
}

export function ScheduleDetailView({
  canManage,
  detail,
  factoryId,
  labels,
  timezone,
}: {
  canManage: boolean;
  detail: ScheduleDetail;
  factoryId: string;
  labels: ScheduleLabels;
  timezone: string;
}) {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<Tab>("Machine Gantt");
  const [published, setPublished] = useState(detail.isPublished);
  const [status, setStatus] = useState<FormStatusValue | null>(null);
  const metrics = detail.metrics;
  const provenance = objectiveProvenance(detail);
  const diagnosticRecord = asRecord(detail.diagnostics);
  const timelineMarkers = useMemo(() => scheduleTimelineMarkers(detail), [detail]);
  const warnings = useMemo(() => {
    const values: unknown[] = [...detail.warnings];
    for (const key of ["resultDiagnostics", "validationIssues"]) {
      const items = diagnosticRecord?.[key];
      if (Array.isArray(items)) values.push(...items);
    }
    return values;
  }, [detail.warnings, diagnosticRecord]);

  async function publish() {
    setStatus(null);
    try {
      await apiRequestWithSession(`factories/${factoryId}/schedules/${detail.id}/publish`, {
        method: "POST",
      });
      setPublished(true);
      setStatus({
        error: false,
        text: "Schedule published. It is now the factory’s active reference plan.",
      });
      router.refresh();
    } catch (caught) {
      setStatus(toFormStatus(caught, "Schedule publication"));
    }
  }

  async function download() {
    setStatus(null);
    try {
      const blob = await apiDownloadWithSession(
        `factories/${factoryId}/schedules/${detail.id}/export?format=csv`,
      );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `schedule-${detail.id}-operations.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setStatus(toFormStatus(caught, "Schedule CSV"));
    }
  }

  return (
    <>
      <header className="schedule-detail-header">
        <div>
          <div className="detail-eyeline">
            <ScheduleStatusBadge status={detail.status} />
            {published ? (
              <span className="published-chip">
                <RadioTower aria-hidden="true" /> Published
              </span>
            ) : (
              <span className="data-chip">Unpublished</span>
            )}
          </div>
          <h1>{detail.name}</h1>
          <p>
            {labelAlgorithm(detail.algorithm)} · {labelObjective(detail.objectiveMode)} · created{" "}
            {new Date(detail.createdAt).toLocaleString()}
          </p>
        </div>
        <div className="heading-actions">
          {canManage && finalSuccessStatuses.has(detail.status) ? (
            <>
              <Link className="secondary-button" href={`/schedules/${detail.id}/disrupt`}>
                <TriangleAlert aria-hidden="true" /> Record disruption
              </Link>
              <Link className="secondary-button" href={`/experiments?schedule=${detail.id}`}>
                <FlaskConical aria-hidden="true" /> Simulate
              </Link>
            </>
          ) : null}
          <button className="secondary-button" onClick={download} type="button">
            <Download aria-hidden="true" /> Export CSV
          </button>
          <button className="secondary-button" onClick={() => window.print()} type="button">
            <Printer aria-hidden="true" /> Print
          </button>
          {canManage && !published && finalSuccessStatuses.has(detail.status) ? (
            <button className="primary-button" onClick={publish} type="button">
              <RadioTower aria-hidden="true" /> Publish
            </button>
          ) : null}
        </div>
      </header>

      {!finalSuccessStatuses.has(detail.status) ? (
        <section className="status-guidance" role="status">
          <strong>
            {detail.status === "INFEASIBLE"
              ? "No feasible schedule satisfies every hard constraint."
              : detail.status === "TIME_LIMIT_NO_SOLUTION"
                ? "The time limit ended before a feasible assignment was found."
                : "This run did not produce a publishable schedule."}
          </strong>
          <p>
            {detail.status === "INFEASIBLE"
              ? "Inspect Warnings for the exact candidate or calendar conflicts, then correct master data or reduce scope."
              : "Review diagnostics, increase the bounded time limit, or reduce the order scope. Existing hard constraints remain unchanged."}
          </p>
          {canManage ? (
            <Link className="secondary-button" href="/schedules/new">
              <RefreshCw aria-hidden="true" /> Create adjusted run
            </Link>
          ) : null}
        </section>
      ) : null}
      <FormStatus status={status} />

      <section className="kpi-grid schedule-kpis" aria-label="Schedule performance indicators">
        {kpi("Makespan", formatMinutes(metrics?.makespanMinutes))}
        {kpi(
          "On-time rate",
          formatBasisPoints(metrics?.onTimeRateBp),
          metrics ? `${metrics.onTimeOrders}/${metrics.completedOrders} orders` : undefined,
        )}
        {kpi("Total tardiness", formatMinutes(metrics?.totalTardinessMinutes))}
        {kpi("Setup", formatMinutes(metrics?.totalSetupMinutes))}
        {kpi("Exact overtime", formatMinutes(metrics?.totalExactOvertimeMinutes))}
        {kpi("Workload range", formatBasisPoints(metrics?.workloadRangeBp))}
        {kpi("Risk excess", String(metrics?.totalExposureExcess ?? "—"))}
        {kpi("Estimated cost", formatPaise(metrics?.totalEstimatedCostPaise))}
      </section>

      <div className="schedule-tabs" role="tablist" aria-label="Schedule evidence views">
        {tabs.map((tab) => (
          <button
            aria-controls="schedule-tab-panel"
            aria-selected={activeTab === tab}
            id={`tab-${tab.replaceAll(" ", "-")}`}
            key={tab}
            onClick={() => setActiveTab(tab)}
            role="tab"
            type="button"
          >
            {tab}
          </button>
        ))}
      </div>
      <section
        aria-labelledby={`tab-${activeTab.replaceAll(" ", "-")}`}
        className="panel schedule-tab-panel"
        id="schedule-tab-panel"
        role="tabpanel"
      >
        {activeTab === "Machine Gantt" ? (
          <GanttChart
            horizonMinutes={detail.horizonMinutes}
            labels={labels}
            markers={timelineMarkers}
            metrics={metrics}
            operations={detail.operations}
            perspective="machine"
            planningStartAt={detail.planningStartAt}
            timezone={timezone}
          />
        ) : null}
        {activeTab === "Worker Gantt" ? (
          <GanttChart
            horizonMinutes={detail.horizonMinutes}
            labels={labels}
            markers={timelineMarkers}
            operations={detail.operations}
            perspective="worker"
            planningStartAt={detail.planningStartAt}
            timezone={timezone}
          />
        ) : null}
        {activeTab === "Operations" && detail.operations.length ? (
          <div className="data-table-wrap">
            <div className="panel-heading">
              <div>
                <p className="page-kicker">Accessible chart alternative</p>
                <h2>Scheduled operations</h2>
              </div>
              <span className="data-chip">{detail.operations.length} operations</span>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Order / sequence</th>
                  <th scope="col">Setup starts</th>
                  <th scope="col">Processing starts</th>
                  <th scope="col">Ends</th>
                  <th scope="col">Machine</th>
                  <th scope="col">Worker</th>
                  <th scope="col">Setup / process</th>
                  <th scope="col">Risk</th>
                </tr>
              </thead>
              <tbody>
                {detail.operations.map((operation) => (
                  <tr key={operation.operationId}>
                    <td>
                      <span className="code-value">
                        {labels.orders[operation.orderId] ?? operation.orderId}
                      </span>
                      <small className="table-secondary">
                        Operation {operation.sequenceNo} · {operation.operationId.slice(0, 8)}
                      </small>
                    </td>
                    <td>
                      {formatMinuteInTimezone(detail.planningStartAt, operation.start, timezone)}
                      <small className="table-secondary">Minute {operation.start}</small>
                    </td>
                    <td>
                      {formatMinuteInTimezone(
                        detail.planningStartAt,
                        operation.start + operation.setupMinutes,
                        timezone,
                      )}
                      <small className="table-secondary">
                        Minute {operation.start + operation.setupMinutes}
                      </small>
                    </td>
                    <td>
                      {formatMinuteInTimezone(detail.planningStartAt, operation.end, timezone)}
                      <small className="table-secondary">Minute {operation.end}</small>
                    </td>
                    <td>{labels.machines[operation.machineId] ?? operation.machineId}</td>
                    <td>{labels.workers[operation.workerId] ?? operation.workerId}</td>
                    <td>
                      {operation.setupMinutes}m / {operation.processingMinutes}m
                    </td>
                    <td>{operation.riskScore}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : activeTab === "Operations" ? (
          <EmptyState
            action={
              <button
                className="secondary-button"
                onClick={() => setActiveTab("Warnings")}
                type="button"
              >
                Review warnings
              </button>
            }
            description="This run did not produce feasible assignments. Review its warnings and diagnostics before adjusting the input."
            title="No scheduled operations."
          />
        ) : null}
        {activeTab === "Orders" ? (
          <div className="data-table-wrap">
            <div className="panel-heading">
              <div>
                <p className="page-kicker">Delivery evidence</p>
                <h2>Order completion and tardiness</h2>
              </div>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Order</th>
                  <th scope="col">Completion</th>
                  <th scope="col">Tardiness</th>
                  <th scope="col">Outcome</th>
                </tr>
              </thead>
              <tbody>
                {entries(metrics?.orderCompletionMinutes).map(([orderId, completion]) => {
                  const tardiness = Number(metrics?.orderTardinessMinutes?.[orderId] ?? 0);
                  return (
                    <tr key={orderId}>
                      <td>{labels.orders[orderId] ?? orderId}</td>
                      <td>{formatMinutes(Number(completion))}</td>
                      <td>{formatMinutes(tardiness)}</td>
                      <td>{tardiness === 0 ? "On time" : "Late"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {!entries(metrics?.orderCompletionMinutes).length ? (
              <EmptyState
                description="This run did not persist completion evidence, usually because it has no feasible result."
                title="No order breakdown."
              />
            ) : null}
          </div>
        ) : null}
        {activeTab === "Workload" ? (
          <div className="data-table-wrap">
            <div className="panel-heading">
              <div>
                <p className="page-kicker">Human-centred evidence</p>
                <h2>Worker load, overtime, and exposure</h2>
              </div>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Worker</th>
                  <th scope="col">Busy</th>
                  <th scope="col">Utilisation</th>
                  <th scope="col">Exact overtime</th>
                  <th scope="col">Exposure index</th>
                  <th scope="col">Exposure excess</th>
                </tr>
              </thead>
              <tbody>
                {entries(metrics?.workerBusyMinutes).map(([workerId, busy]) => (
                  <tr key={workerId}>
                    <td>{labels.workers[workerId] ?? workerId}</td>
                    <td>{formatMinutes(Number(busy))}</td>
                    <td>{formatBasisPoints(metrics?.workerUtilizationBp?.[workerId])}</td>
                    <td>{formatMinutes(metrics?.workerExactOvertimeMinutes?.[workerId])}</td>
                    <td>{metrics?.workerExposureIndex?.[workerId] ?? 0}</td>
                    <td>{metrics?.workerExposureExcess?.[workerId] ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!entries(metrics?.workerBusyMinutes).length ? (
              <EmptyState
                description="No feasible worker assignments were persisted for this run."
                title="No worker breakdown."
              />
            ) : null}
          </div>
        ) : null}
        {activeTab === "Objective" ? (
          <div>
            <div className="panel-heading">
              <div>
                <p className="page-kicker">Weighted score · not a physical unit</p>
                <h2>Objective contribution</h2>
              </div>
              <strong className="objective-total">{detail.objectiveValue ?? "—"}</strong>
            </div>
            {provenance ? (
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Component</th>
                    <th scope="col">Raw metric</th>
                    <th scope="col">Effective weight</th>
                    <th scope="col">Scale</th>
                    <th scope="col">Weighted contribution</th>
                  </tr>
                </thead>
                <tbody>
                  {entries(provenance.weightedContributions).map(([key, contribution]) => (
                    <tr key={key}>
                      <td>{key.replaceAll(/([A-Z])/g, " $1")}</td>
                      <td>{String(asRecord(provenance.rawComponents)?.[key] ?? "—")}</td>
                      <td>{String(asRecord(provenance.effectiveWeights)?.[key] ?? "—")}</td>
                      <td>{String(asRecord(provenance.scales)?.[key] ?? "—")}</td>
                      <td>{String(contribution)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <EmptyState
                description="Dispatching baselines may report operational metrics without an optimiser objective."
                title="No weighted objective provenance."
              />
            )}
          </div>
        ) : null}
        {activeTab === "Warnings" ? (
          <div>
            <div className="panel-heading">
              <div>
                <p className="page-kicker">No hidden relaxation</p>
                <h2>Warnings and diagnostics</h2>
              </div>
              <span className="data-chip">{warnings.length} records</span>
            </div>
            {warnings.length ? (
              <ol className="diagnostic-list">
                {warnings.map((warning, index) => (
                  <li key={index}>{displayDiagnostic(warning)}</li>
                ))}
              </ol>
            ) : (
              <EmptyState
                description="The independently validated result did not emit a warning or issue."
                title="No warnings recorded."
              />
            )}
          </div>
        ) : null}
        {activeTab === "Provenance" ? (
          <div>
            <div className="snapshot-notice">
              <ShieldIcon />
              <div>
                <strong>Immutable problem snapshot</strong>
                <p>
                  Later master-data changes do not alter this run. Compare input hashes before
                  attributing differences only to algorithms.
                </p>
              </div>
            </div>
            <dl className="provenance-grid">
              <div>
                <dt>Input SHA-256</dt>
                <dd>
                  <code>{detail.inputHash}</code>
                </dd>
              </div>
              <div>
                <dt>Planning start</dt>
                <dd>{new Date(detail.planningStartAt).toISOString()}</dd>
              </div>
              <div>
                <dt>Horizon</dt>
                <dd>{detail.horizonMinutes} minutes</dd>
              </div>
              <div>
                <dt>Solver status detail</dt>
                <dd>{detail.solverStatusDetail ?? "—"}</dd>
              </div>
              <div>
                <dt>Solve time</dt>
                <dd>
                  {detail.solveTimeMs === null || detail.solveTimeMs === undefined
                    ? "—"
                    : `${detail.solveTimeMs} ms`}
                </dd>
              </div>
              <div>
                <dt>Seed / workers</dt>
                <dd>
                  {detail.randomSeed} / {detail.searchWorkers}
                </dd>
              </div>
              <div>
                <dt>Objective / best bound</dt>
                <dd>
                  {detail.objectiveValue ?? "—"} / {detail.bestBound ?? "—"}
                </dd>
              </div>
              <div>
                <dt>Relative gap</dt>
                <dd>{detail.relativeGap ?? "—"}</dd>
              </div>
              <div>
                <dt>Source run</dt>
                <dd>
                  {detail.sourceScheduleRunId ? (
                    <Link className="table-link" href={`/schedules/${detail.sourceScheduleRunId}`}>
                      {detail.sourceScheduleRunId}
                    </Link>
                  ) : (
                    "Original plan"
                  )}
                </dd>
              </div>
            </dl>
          </div>
        ) : null}
      </section>
    </>
  );
}

function ShieldIcon() {
  return (
    <span aria-hidden="true" className="snapshot-icon">
      #
    </span>
  );
}
