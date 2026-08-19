"use client";

import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  GitCompareArrows,
  LoaderCircle,
  Plus,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { DiagnosticPanel } from "@/components/feedback/diagnostic-panel";
import { EmptyState } from "@/components/feedback/empty-state";
import { ApiError } from "@/lib/api/errors";
import { extractDiagnostics } from "@/lib/api/diagnostics";
import type { components } from "@/lib/api/generated/schema";
import { apiRequestWithSession } from "@/lib/api/session-client";
import {
  formatBasisPoints,
  formatMinutes,
  formatPaise,
  type ApiEnvelope,
  type ScheduleDetail,
  type ScheduleExecution,
  type ScheduleLabels,
  type ScheduleOperation,
} from "@/components/schedules/schedule-model";
import { ScheduleStatusBadge } from "@/components/schedules/status-badge";

import {
  buildObservedDays,
  factoryDateTimeAtMinute,
  minuteFromFactoryDateTime,
} from "./recovery-time";

type Disruption = components["schemas"]["Disruption"];
type DisruptionType = components["schemas"]["DisruptionType"];
type InterruptionPolicy = components["schemas"]["InterruptionPolicy"];
type PreviewResult = components["schemas"]["RecoveryPreviewResult"];
type RecoveryComparison = components["schemas"]["PersistedRecoveryComparison"];
type RepairMode = components["schemas"]["RepairMode"];
type Strategy = RepairMode | "COMPARE";

interface RecoveryOrder {
  code: string;
  id: string;
  materialReadyMinute: number;
  priority: number;
  released: boolean;
}

const steps = ["Current state", "Disruptions", "Impact", "Strategy", "Results"];
const types: Array<{ label: string; value: DisruptionType }> = [
  { label: "Machine breakdown", value: "MACHINE_BREAKDOWN" },
  { label: "Worker absence", value: "WORKER_ABSENCE" },
  { label: "Material delay", value: "MATERIAL_DELAY" },
  { label: "Urgent order", value: "URGENT_ORDER" },
];

function operationMatches(
  left: ScheduleOperation | undefined,
  right: ScheduleOperation | undefined,
): boolean {
  return Boolean(
    left &&
    right &&
    left.machineId === right.machineId &&
    left.workerId === right.workerId &&
    left.start === right.start &&
    left.end === right.end,
  );
}

export function RecoveryConsole({
  canManage,
  detail,
  factoryId,
  labels,
  machines,
  orders,
  timezone,
  workers,
}: {
  canManage: boolean;
  detail: ScheduleDetail;
  factoryId: string;
  labels: ScheduleLabels;
  machines: Array<{ id: string; label: string }>;
  orders: RecoveryOrder[];
  timezone: string;
  workers: Array<{ id: string; label: string }>;
}) {
  const sourceOrderIds = useMemo(
    () => new Set(detail.operations.map((operation) => operation.orderId)),
    [detail.operations],
  );
  const sourceOrders = orders.filter((order) => sourceOrderIds.has(order.id));
  const urgentOrders = orders.filter((order) => order.released && !sourceOrderIds.has(order.id));
  const initialObserved = factoryDateTimeAtMinute(detail.planningStartAt, 0, timezone);
  const horizonEnd = factoryDateTimeAtMinute(
    detail.planningStartAt,
    detail.horizonMinutes,
    timezone,
  );
  const observedDays = useMemo(
    () => buildObservedDays(detail.planningStartAt, detail.horizonMinutes, timezone),
    [detail.horizonMinutes, detail.planningStartAt, timezone],
  );
  const [observedDate, setObservedDate] = useState(initialObserved.date);
  const [observedTime, setObservedTime] = useState(initialObserved.time);
  const [disruptionType, setDisruptionType] = useState<DisruptionType>("MACHINE_BREAKDOWN");
  const [disruptions, setDisruptions] = useState<Disruption[]>([]);
  const [endMinute, setEndMinute] = useState(60);
  const [error, setError] = useState<string[]>([]);
  const [freezeWindow, setFreezeWindow] = useState(60);
  const [bufferMinutes, setBufferMinutes] = useState(0);
  const [comparisonTolerance, setComparisonTolerance] = useState(1000);
  const [isWorking, setIsWorking] = useState(false);
  const [machineId, setMachineId] = useState(machines[0]?.id ?? "");
  const [materialOrderId, setMaterialOrderId] = useState(sourceOrders[0]?.id ?? "");
  const [newMaterialReady, setNewMaterialReady] = useState(
    (sourceOrders[0]?.materialReadyMinute ?? 0) + 60,
  );
  const [name, setName] = useState(`Recovery ${new Date().toISOString().slice(0, 10)}`);
  const [policy, setPolicy] = useState<InterruptionPolicy>("UNAFFECTED");
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [result, setResult] = useState<ScheduleExecution | null>(null);
  const [comparison, setComparison] = useState<RecoveryComparison | null>(null);
  const [startMinute, setStartMinute] = useState(0);
  const [step, setStep] = useState(0);
  const [strategy, setStrategy] = useState<Strategy>("COMPARE");
  const [urgentOrderId, setUrgentOrderId] = useState(urgentOrders[0]?.id ?? "");
  const [workerId, setWorkerId] = useState(workers[0]?.id ?? "");

  const observedMinute = useMemo(
    () => minuteFromFactoryDateTime(detail.planningStartAt, observedDate, observedTime, timezone),
    [detail.planningStartAt, observedDate, observedTime, timezone],
  );
  const observedTimeError =
    observedMinute === null
      ? "Choose an unambiguous local date and time. Daylight-saving gaps or repeated times cannot be inferred."
      : observedMinute < 0
        ? "The observed time is before this schedule's planning start."
        : observedMinute > detail.horizonMinutes
          ? "The observed time is after this schedule's planning horizon."
          : null;
  const observedTimeValid = observedTimeError === null;
  const currentMinute = observedTimeValid ? observedMinute! : 0;
  const observedDay = observedDays.find((day) => day.date === observedDate);

  function selectObservedDate(nextDate: string) {
    let nextTime = observedTime;
    if (nextDate === initialObserved.date && nextTime < initialObserved.time) {
      nextTime = initialObserved.time;
    }
    if (nextDate === horizonEnd.date && nextTime > horizonEnd.time) {
      nextTime = horizonEnd.time;
    }
    setObservedDate(nextDate);
    setObservedTime(nextTime);
  }

  const inferred = useMemo(
    () =>
      observedTimeValid
        ? {
            completed: detail.operations.filter((operation) => operation.end <= currentMinute),
            inProgress: detail.operations.filter(
              (operation) => operation.start <= currentMinute && currentMinute < operation.end,
            ),
            pending: detail.operations.filter((operation) => operation.start > currentMinute),
          }
        : { completed: [], inProgress: [], pending: [] },
    [currentMinute, detail.operations, observedTimeValid],
  );
  const intersecting = useMemo(() => {
    if (disruptionType !== "MACHINE_BREAKDOWN" && disruptionType !== "WORKER_ABSENCE") return [];
    return detail.operations.filter((operation) => {
      const sameResource =
        disruptionType === "MACHINE_BREAKDOWN"
          ? operation.machineId === machineId
          : operation.workerId === workerId;
      return sameResource && operation.start < endMinute && startMinute < operation.end;
    });
  }, [detail.operations, disruptionType, endMinute, machineId, startMinute, workerId]);
  const inProgressIntersection = intersecting.some(
    (operation) => operation.start <= currentMinute && currentMinute < operation.end,
  );

  function addDisruption() {
    setError([]);
    if (
      (disruptionType === "MACHINE_BREAKDOWN" || disruptionType === "WORKER_ABSENCE") &&
      endMinute <= startMinute
    ) {
      setError(["The disruption end must be after its start."]);
      return;
    }
    if (inProgressIntersection && policy === "UNAFFECTED") {
      setError([
        "Select resume-remaining or restart-full for the intersecting in-progress operation.",
      ]);
      return;
    }
    let disruption: Disruption = { id: crypto.randomUUID(), startMinute, type: disruptionType };
    if (disruptionType === "MACHINE_BREAKDOWN")
      disruption = { ...disruption, endMinute, interruptionPolicy: policy, machineId };
    if (disruptionType === "WORKER_ABSENCE")
      disruption = { ...disruption, endMinute, interruptionPolicy: policy, workerId };
    if (disruptionType === "MATERIAL_DELAY")
      disruption = {
        ...disruption,
        newMaterialReadyMinute: newMaterialReady,
        orderId: materialOrderId,
      };
    if (disruptionType === "URGENT_ORDER") disruption = { ...disruption, orderId: urgentOrderId };
    setDisruptions((current) => [...current, disruption]);
  }

  function requestBody(mode: RepairMode = strategy === "COMPARE" ? "LOCAL_REPAIR" : strategy) {
    return {
      currentMinute,
      disruptions,
      name,
      recovery: {
        affectedResourceBufferMinutes: bufferMinutes,
        comparisonToleranceBp: comparisonTolerance,
        freezeWindowMinutes: freezeWindow,
        repairMode: mode,
      },
    };
  }

  async function previewImpact() {
    setError([]);
    setIsWorking(true);
    setStep(2);
    try {
      const response = await apiRequestWithSession<ApiEnvelope<PreviewResult>>(
        `factories/${factoryId}/schedules/${detail.id}/disruptions/preview`,
        { body: requestBody(), method: "POST", timeoutMs: 30_000 },
      );
      setPreview(response.data);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? extractDiagnostics(caught) : ["Impact preview failed."],
      );
    } finally {
      setIsWorking(false);
    }
  }

  async function repair() {
    if (!preview) return;
    setError([]);
    setIsWorking(true);
    setResult(null);
    setComparison(null);
    setStep(4);
    try {
      if (strategy === "COMPARE") {
        const response = await apiRequestWithSession<ApiEnvelope<RecoveryComparison>>(
          `factories/${factoryId}/schedules/${detail.id}/reschedule/compare-strategies`,
          {
            body: requestBody(),
            idempotencyKey: crypto.randomUUID(),
            method: "POST",
            timeoutMs: 150_000,
          },
        );
        setComparison(response.data);
      } else {
        const response = await apiRequestWithSession<ApiEnvelope<ScheduleExecution>>(
          `factories/${factoryId}/schedules/${detail.id}/reschedule`,
          {
            body: requestBody(strategy),
            idempotencyKey: crypto.randomUUID(),
            method: "POST",
            timeoutMs: 90_000,
          },
        );
        setResult(response.data);
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError ? extractDiagnostics(caught) : ["Recovery execution failed."],
      );
    } finally {
      setIsWorking(false);
    }
  }

  const displayRuns = comparison ? [comparison.local, comparison.full] : result ? [result] : [];
  return (
    <section className="recovery-shell">
      {!detail.isPublished ? (
        <div className="snapshot-warning" role="alert">
          <AlertTriangle aria-hidden="true" />
          <div>
            <strong>This source schedule is not published.</strong>
            <p>
              You may explore recovery, but confirm that the selected run reflects the accepted
              shop-floor plan.
            </p>
          </div>
        </div>
      ) : null}
      <ol className="recovery-progress" aria-label="Recovery workflow">
        {steps.map((label, index) => (
          <li className={step === index ? "current" : index < step ? "complete" : ""} key={label}>
            <span>{index < step ? <Check aria-hidden="true" /> : index + 1}</span>
            {label}
          </li>
        ))}
      </ol>
      <div className="panel recovery-panel">
        {step === 0 ? (
          <div className="recovery-section">
            <p className="page-kicker">Step 1 · observed time</p>
            <h2>Capture current state</h2>
            <p className="section-intro">
              This version infers execution state from the accepted planned timeline. Confirm the
              observed factory-local date and time before using it; no actual status is silently
              invented.
            </p>
            <section className="observed-time-station" aria-labelledby="observed-time-heading">
              <header>
                <div>
                  <p className="page-kicker">Factory clock</p>
                  <h3 id="observed-time-heading">When was this state observed?</h3>
                </div>
                <span className="data-chip">{timezone}</span>
              </header>
              <div className="observed-time-grid">
                <label className="form-field">
                  Planning day
                  <select
                    aria-label="Observed planning day"
                    onChange={(event) => selectObservedDate(event.target.value)}
                    value={observedDate}
                  >
                    {observedDays.map((day, index) => (
                      <option key={day.date} value={day.date}>
                        Day {index + 1} · {day.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-field">
                  Date
                  <input
                    aria-label="Observed date"
                    max={horizonEnd.date}
                    min={initialObserved.date}
                    onChange={(event) => selectObservedDate(event.target.value)}
                    type="date"
                    value={observedDate}
                  />
                </label>
                <label className="form-field">
                  Time
                  <input
                    aria-label="Observed time"
                    onChange={(event) => setObservedTime(event.target.value)}
                    step={60}
                    type="time"
                    value={observedTime}
                  />
                </label>
              </div>
              {observedTimeError ? (
                <p className="form-status form-status-error" role="alert">
                  {observedTimeError}
                </p>
              ) : (
                <dl className="observed-time-evidence" aria-label="Derived observed time">
                  <div>
                    <dt>Selected moment</dt>
                    <dd>
                      {observedDay?.label ?? observedDate} · {observedTime}
                    </dd>
                  </div>
                  <div>
                    <dt>Planning position</dt>
                    <dd>
                      Minute {currentMinute} of {detail.horizonMinutes}
                    </dd>
                  </div>
                  <div>
                    <dt>Interpretation</dt>
                    <dd>Factory local time · {timezone}</dd>
                  </div>
                </dl>
              )}
            </section>
            {observedTimeValid ? (
              <div className="state-counts">
                <article>
                  <strong>{inferred.completed.length}</strong>
                  <span>Completed / frozen</span>
                </article>
                <article>
                  <strong>{inferred.inProgress.length}</strong>
                  <span>In progress</span>
                </article>
                <article>
                  <strong>{inferred.pending.length}</strong>
                  <span>Pending</span>
                </article>
              </div>
            ) : null}
            {observedTimeValid && inferred.inProgress.length ? (
              <ul className="compact-operation-list">
                {inferred.inProgress.map((operation) => (
                  <li key={operation.operationId}>
                    {labels.orders[operation.orderId] ?? operation.orderId} · operation{" "}
                    {operation.sequenceNo} · machine{" "}
                    {labels.machines[operation.machineId] ?? operation.machineId} · worker{" "}
                    {labels.workers[operation.workerId] ?? operation.workerId}
                  </li>
                ))}
              </ul>
            ) : observedTimeValid ? (
              <EmptyState
                compact
                description="The selected date and time fall between planned operations; confirm that they match the observed shop-floor clock."
                title="No operation crosses this exact time."
              />
            ) : null}
          </div>
        ) : null}

        {step === 1 ? (
          <div className="recovery-section">
            <p className="page-kicker">Step 2 · explicit events</p>
            <h2>Add disruptions</h2>
            <p className="section-intro">
              Intervals use half-open minute ranges [start, end). Add one or more events before
              previewing impact.
            </p>
            <div className="disruption-builder">
              <div className="type-switcher" role="radiogroup" aria-label="Disruption type">
                {types.map((item) => (
                  <label
                    className={disruptionType === item.value ? "selected" : ""}
                    key={item.value}
                  >
                    <input
                      checked={disruptionType === item.value}
                      name="disruption-type"
                      onChange={() => setDisruptionType(item.value)}
                      type="radio"
                    />
                    {item.label}
                  </label>
                ))}
              </div>
              <div className="form-grid form-grid-four">
                <label className="form-field">
                  Start minute
                  <input
                    aria-label="Disruption start minute"
                    min={0}
                    type="number"
                    value={startMinute}
                    onChange={(event) => setStartMinute(event.target.valueAsNumber)}
                  />
                </label>
                {disruptionType === "MACHINE_BREAKDOWN" ? (
                  <label className="form-field">
                    Machine
                    <select
                      aria-label="Affected machine"
                      value={machineId}
                      onChange={(event) => setMachineId(event.target.value)}
                    >
                      {machines.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                {disruptionType === "WORKER_ABSENCE" ? (
                  <label className="form-field">
                    Worker
                    <select
                      aria-label="Absent worker"
                      value={workerId}
                      onChange={(event) => setWorkerId(event.target.value)}
                    >
                      {workers.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                {disruptionType === "MACHINE_BREAKDOWN" || disruptionType === "WORKER_ABSENCE" ? (
                  <>
                    <label className="form-field">
                      End minute
                      <input
                        aria-label="Disruption end minute"
                        min={1}
                        type="number"
                        value={endMinute}
                        onChange={(event) => setEndMinute(event.target.valueAsNumber)}
                      />
                    </label>
                    <label className="form-field">
                      In-progress policy
                      <select
                        aria-label="Interruption policy"
                        value={policy}
                        onChange={(event) => setPolicy(event.target.value as InterruptionPolicy)}
                      >
                        <option value="UNAFFECTED">No interruption</option>
                        <option value="RESUME_REMAINING_AFTER_RECOVERY">
                          Resume remaining work
                        </option>
                        <option value="RESTART_FULL_OPERATION_AFTER_RECOVERY">
                          Restart full operation
                        </option>
                      </select>
                    </label>
                  </>
                ) : null}
                {disruptionType === "MATERIAL_DELAY" ? (
                  <>
                    <label className="form-field">
                      Source order
                      <select
                        aria-label="Delayed order"
                        value={materialOrderId}
                        onChange={(event) => {
                          const selected = sourceOrders.find(
                            (order) => order.id === event.target.value,
                          );
                          setMaterialOrderId(event.target.value);
                          if (selected) setNewMaterialReady(selected.materialReadyMinute + 60);
                        }}
                      >
                        {sourceOrders.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.code}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="form-field">
                      New material-ready minute
                      <input
                        aria-label="New material-ready minute"
                        min={0}
                        type="number"
                        value={newMaterialReady}
                        onChange={(event) => setNewMaterialReady(event.target.valueAsNumber)}
                      />
                    </label>
                  </>
                ) : null}
                {disruptionType === "URGENT_ORDER" ? (
                  <label className="form-field">
                    Additional released order
                    <select
                      aria-label="Urgent released order"
                      value={urgentOrderId}
                      onChange={(event) => setUrgentOrderId(event.target.value)}
                    >
                      {urgentOrders.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.code} · P{item.priority}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
              </div>
              {disruptionType === "MACHINE_BREAKDOWN" || disruptionType === "WORKER_ABSENCE" ? (
                <div
                  className={inProgressIntersection ? "intersection-alert" : "intersection-preview"}
                >
                  <strong>{intersecting.length} planned operations intersect this interval.</strong>
                  <p>
                    {inProgressIntersection
                      ? "At least one is in progress at the observed minute; an explicit resume/restart policy is required."
                      : "No intersecting operation is inferred in progress at the observed minute."}
                  </p>
                </div>
              ) : null}
              {disruptionType === "URGENT_ORDER" && !urgentOrders.length ? (
                <p className="form-status form-status-error" role="alert">
                  No additional released order is available outside this source schedule.
                </p>
              ) : null}
              <button
                className="secondary-button"
                disabled={disruptionType === "URGENT_ORDER" && !urgentOrderId}
                onClick={addDisruption}
                type="button"
              >
                <Plus aria-hidden="true" /> Add disruption
              </button>
            </div>
            <DiagnosticPanel diagnostics={error} title="Recovery is blocked" />
            <div className="disruption-list">
              <h3>Queued disruptions</h3>
              {disruptions.length ? (
                <ol>
                  {disruptions.map((item, index) => (
                    <li key={item.id}>
                      <strong>{item.type.replaceAll("_", " ")}</strong>
                      <span>
                        start {item.startMinute}
                        {item.endMinute === null || item.endMinute === undefined
                          ? ""
                          : ` · end ${item.endMinute}`}
                      </span>
                      <button
                        aria-label={`Remove disruption ${index + 1}`}
                        onClick={() =>
                          setDisruptions((current) =>
                            current.filter((entry) => entry.id !== item.id),
                          )
                        }
                        type="button"
                      >
                        Remove
                      </button>
                    </li>
                  ))}
                </ol>
              ) : (
                <EmptyState
                  compact
                  description="Add at least one explicit shop-floor event before previewing its impact."
                  title="No disruptions added."
                />
              )}
            </div>
          </div>
        ) : null}

        {step === 2 ? (
          <div className="recovery-section">
            <p className="page-kicker">Step 3 · backend classification</p>
            <h2>Preview affected operations</h2>
            {isWorking ? (
              <WorkingState text="Classifying completed, in-progress, affected, and movable operations…" />
            ) : null}
            {preview ? (
              <>
                <div className="state-counts preview-counts">
                  <article>
                    <strong>
                      {
                        preview.preview.classifications.filter((item) => item.state === "COMPLETED")
                          .length
                      }
                    </strong>
                    <span>Completed frozen</span>
                  </article>
                  <article>
                    <strong>
                      {
                        preview.preview.classifications.filter(
                          (item) => item.state === "IN_PROGRESS",
                        ).length
                      }
                    </strong>
                    <span>In progress</span>
                  </article>
                  <article>
                    <strong>{preview.preview.directlyAffectedOperationIds.length}</strong>
                    <span>Directly affected</span>
                  </article>
                  <article>
                    <strong>
                      {preview.preview.affectedOperationIds.length -
                        preview.preview.directlyAffectedOperationIds.length}
                    </strong>
                    <span>Downstream / buffered</span>
                  </article>
                  <article>
                    <strong>{preview.preview.frozenOperationIds.length}</strong>
                    <span>Frozen total</span>
                  </article>
                  <article>
                    <strong>{preview.preview.movableOperationIds.length}</strong>
                    <span>Movable</span>
                  </article>
                </div>
                {preview.preview.classifications.length ? (
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Operation</th>
                        <th scope="col">State</th>
                        <th scope="col">Direct</th>
                        <th scope="col">Reason evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.preview.classifications.map((item) => {
                        const source = detail.operations.find(
                          (operation) => operation.operationId === item.operationId,
                        );
                        return (
                          <tr key={item.operationId}>
                            <td>
                              {source
                                ? `${labels.orders[source.orderId] ?? source.orderId} / op ${source.sequenceNo}`
                                : item.operationId}
                            </td>
                            <td>{item.state.replaceAll("_", " ")}</td>
                            <td>{item.directlyAffected ? "Yes" : "No"}</td>
                            <td>
                              {item.affectedReasonCodes.length
                                ? item.affectedReasonCodes.join(", ").replaceAll("_", " ")
                                : "None"}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                ) : (
                  <EmptyState
                    description="The backend found no source operations to classify for this recovery request."
                    title="No affected-operation classifications."
                  />
                )}
              </>
            ) : null}
            <DiagnosticPanel diagnostics={error} title="Recovery is blocked" />
          </div>
        ) : null}

        {step === 3 ? (
          <div className="recovery-section">
            <p className="page-kicker">Step 4 · bounded repair</p>
            <h2>Choose a recovery strategy</h2>
            <div
              className="method-grid recovery-methods"
              role="radiogroup"
              aria-label="Recovery strategy"
            >
              {(
                [
                  {
                    value: "LOCAL_REPAIR",
                    label: "Local repair",
                    text: "Move affected work only; preserve unaffected pending operations.",
                  },
                  {
                    value: "FREEZE_WINDOW",
                    label: "Freeze window",
                    text: "Protect near-term starts, then repair the remaining future.",
                  },
                  {
                    value: "FULL_FUTURE",
                    label: "Full future",
                    text: "Freeze completed/protected in-progress work and reconsider future work.",
                  },
                  {
                    value: "COMPARE",
                    label: "Compare local + full",
                    text: "Persist two independent runs and apply the visible tolerance rule.",
                  },
                ] as const
              ).map((item) => (
                <label
                  className={strategy === item.value ? "method-card selected" : "method-card"}
                  key={item.value}
                >
                  <input
                    checked={strategy === item.value}
                    name="strategy"
                    onChange={() => setStrategy(item.value)}
                    type="radio"
                  />
                  <strong>{item.label}</strong>
                  <span>{item.text}</span>
                </label>
              ))}
            </div>
            <div className="form-grid form-grid-four">
              <label className="form-field">
                Recovery name
                <input
                  aria-label="Recovery name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <label className="form-field">
                Freeze window (minutes)
                <input
                  aria-label="Freeze window minutes"
                  min={0}
                  type="number"
                  value={freezeWindow}
                  onChange={(event) => setFreezeWindow(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                Resource buffer (minutes)
                <input
                  aria-label="Affected resource buffer minutes"
                  min={0}
                  type="number"
                  value={bufferMinutes}
                  onChange={(event) => setBufferMinutes(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                Comparison tolerance (bp)
                <input
                  aria-label="Comparison tolerance basis points"
                  min={0}
                  max={10000}
                  type="number"
                  value={comparisonTolerance}
                  onChange={(event) => setComparisonTolerance(event.target.valueAsNumber)}
                />
              </label>
            </div>
            {strategy === "COMPARE" ? (
              <p className="rule-explanation">
                Visible recommendation rule: prefer local when it is feasible and its objective
                under the shared full-run coefficient map is within {comparisonTolerance} bp of full
                future; otherwise prefer the feasible full run. If neither is feasible, no feasible
                recommendation exists.
              </p>
            ) : null}
          </div>
        ) : null}

        {step === 4 ? (
          <div className="recovery-section">
            <p className="page-kicker">Step 5 · immutable outcomes</p>
            <h2>Recovery results</h2>
            {isWorking ? (
              <WorkingState text="The backend is computing and independently validating recovery run(s)…" />
            ) : null}
            {comparison ? (
              <section className="recommendation-card">
                <GitCompareArrows aria-hidden="true" />
                <div>
                  <span>Rule outcome</span>
                  <strong>{comparison.recommendedMode.replaceAll("_", " ")}</strong>
                  <p>{comparison.recommendationReason}</p>
                  <small>
                    Shared scores: local {comparison.localComparableObjective ?? "not available"} /
                    full {comparison.fullComparableObjective ?? "not available"} · tolerance{" "}
                    {comparison.toleranceBp} bp
                  </small>
                </div>
              </section>
            ) : null}
            {displayRuns.length ? (
              <div className="recovery-results">
                {displayRuns.map((entry) => {
                  const completedIds = new Set(
                    preview?.preview.classifications
                      .filter((item) => item.state === "COMPLETED")
                      .map((item) => item.operationId) ?? [],
                  );
                  const source = new Map(
                    detail.operations.map((operation) => [operation.operationId, operation]),
                  );
                  const recovered = new Map(
                    entry.run.operations.map((operation) => [operation.operationId, operation]),
                  );
                  const changedCompleted = [...completedIds].filter(
                    (id) => !operationMatches(source.get(id), recovered.get(id)),
                  );
                  const changed = entry.run.operations.filter(
                    (operation) =>
                      operation.machineChanged ||
                      operation.workerChanged ||
                      (operation.startShiftMinutes ?? 0) !== 0,
                  );
                  return (
                    <article className="panel recovery-result-card" key={entry.run.id}>
                      <header>
                        <div>
                          <ScheduleStatusBadge status={entry.run.status} />
                          <h3>{entry.run.name}</h3>
                        </div>
                        <Link className="secondary-button" href={`/schedules/${entry.run.id}`}>
                          Open run
                        </Link>
                      </header>
                      <div className="mini-kpis">
                        <div>
                          <span>Makespan</span>
                          <strong>{formatMinutes(entry.run.metrics?.makespanMinutes)}</strong>
                        </div>
                        <div>
                          <span>Tardiness</span>
                          <strong>{formatMinutes(entry.run.metrics?.totalTardinessMinutes)}</strong>
                        </div>
                        <div>
                          <span>Overtime</span>
                          <strong>
                            {formatMinutes(entry.run.metrics?.totalExactOvertimeMinutes)}
                          </strong>
                        </div>
                        <div>
                          <span>Cost</span>
                          <strong>{formatPaise(entry.run.metrics?.totalEstimatedCostPaise)}</strong>
                        </div>
                        <div>
                          <span>On time</span>
                          <strong>{formatBasisPoints(entry.run.metrics?.onTimeRateBp)}</strong>
                        </div>
                      </div>
                      <p
                        className={
                          changedCompleted.length ? "form-status form-status-error" : "form-status"
                        }
                      >
                        {changedCompleted.length
                          ? `${changedCompleted.length} completed operations changed unexpectedly.`
                          : `${completedIds.size} completed operations remained unchanged.`}
                      </p>
                      <div className="data-table-wrap">
                        {changed.length ? (
                          <table className="data-table">
                            <thead>
                              <tr>
                                <th scope="col">Changed operation</th>
                                <th scope="col">Machine</th>
                                <th scope="col">Worker</th>
                                <th scope="col">Start shift</th>
                                <th scope="col">Reason / explanation</th>
                              </tr>
                            </thead>
                            <tbody>
                              {changed.map((operation) => (
                                <tr key={operation.operationId}>
                                  <td>
                                    {labels.orders[operation.orderId] ?? operation.orderId} / op{" "}
                                    {operation.sequenceNo}
                                  </td>
                                  <td>{operation.machineChanged ? "Changed" : "Preserved"}</td>
                                  <td>{operation.workerChanged ? "Changed" : "Preserved"}</td>
                                  <td>{formatMinutes(operation.startShiftMinutes)}</td>
                                  <td>
                                    {operation.reasonCodes?.length
                                      ? operation.reasonCodes.join(", ").replaceAll("_", " ")
                                      : "No coded change"}
                                    {operation.explanation ? (
                                      <small className="table-secondary">
                                        {operation.explanation}
                                      </small>
                                    ) : null}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        ) : (
                          <EmptyState
                            description="The accepted assignments are unchanged from the source run."
                            title="No changed operations."
                          />
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : null}
            <DiagnosticPanel diagnostics={error} title="Recovery is blocked" />
          </div>
        ) : null}

        <footer className="wizard-actions">
          <button
            className="secondary-button"
            disabled={step === 0 || isWorking}
            onClick={() => {
              setError([]);
              setStep((current) => current - 1);
            }}
            type="button"
          >
            <ArrowLeft aria-hidden="true" /> Back
          </button>
          {step === 0 ? (
            <button
              className="primary-button"
              disabled={!canManage || !observedTimeValid}
              onClick={() => {
                setStartMinute(currentMinute);
                setStep(1);
              }}
              type="button"
            >
              Add events <ArrowRight aria-hidden="true" />
            </button>
          ) : null}
          {step === 1 ? (
            <button
              className="primary-button"
              disabled={!disruptions.length}
              onClick={previewImpact}
              type="button"
            >
              Preview impact <ArrowRight aria-hidden="true" />
            </button>
          ) : null}
          {step === 2 && preview ? (
            <button className="primary-button" onClick={() => setStep(3)} type="button">
              Choose strategy <ArrowRight aria-hidden="true" />
            </button>
          ) : null}
          {step === 2 && !isWorking && !preview ? (
            <button className="primary-button" onClick={previewImpact} type="button">
              Retry preview
            </button>
          ) : null}
          {step === 3 ? (
            <button
              className="primary-button"
              disabled={!name.trim()}
              onClick={repair}
              type="button"
            >
              <Wrench aria-hidden="true" /> Run recovery
            </button>
          ) : null}
        </footer>
      </div>
    </section>
  );
}

function WorkingState({ text }: { text: string }) {
  return (
    <div className="solve-state" role="status">
      <LoaderCircle aria-hidden="true" className="spin" />
      <div>
        <strong>{text}</strong>
        <p>No hard constraint is relaxed while this request runs.</p>
      </div>
    </div>
  );
}
