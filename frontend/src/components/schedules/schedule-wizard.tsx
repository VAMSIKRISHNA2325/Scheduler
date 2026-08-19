"use client";

import { ArrowLeft, ArrowRight, Check, LoaderCircle, Play, ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { DiagnosticPanel } from "@/components/feedback/diagnostic-panel";
import { EmptyState } from "@/components/feedback/empty-state";
import { ApiError } from "@/lib/api/errors";
import { asRecord, extractDiagnostics } from "@/lib/api/diagnostics";
import { describeFailure } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";

import {
  displayDiagnostic,
  labelAlgorithm,
  labelObjective,
  type ApiEnvelope,
  type ObjectiveMode,
  type ScheduleAlgorithm,
  type ScheduleCreateRequest,
  type ScheduleExecution,
  type ScheduleValidation,
} from "./schedule-model";

/**
 * The backend attaches a structured `details.diagnostics` list for feedback it can be specific
 * about (e.g. which order or operation is at fault). When it can't — a network failure, a timeout,
 * an internal error — fall back to plain-language copy that also says who to contact, instead of
 * surfacing the raw transport error (e.g. "The browser could not reach the scheduling service.").
 */
function failureBullets(
  caught: ApiError,
  subject: string,
  orderLabels: Readonly<Record<string, string>>,
): string[] {
  const hasStructuredDiagnostics = Array.isArray(asRecord(caught.details)?.diagnostics);
  if (hasStructuredDiagnostics) return extractDiagnostics(caught, orderLabels);
  const failure = describeFailure(caught, { subject });
  const action = failure.requestId
    ? `${failure.action} Request ID: ${failure.requestId}.`
    : failure.action;
  return [`${failure.explanation} ${action}`];
}

interface ReleasedOrderOption {
  code: string;
  dueAt: string;
  id: string;
  priority: number;
  quantity: number;
}

type WeightKey =
  | "makespan"
  | "weightedTardiness"
  | "setup"
  | "workloadImbalance"
  | "overtime"
  | "riskExposureExcess"
  | "scheduleInstability";
type Weights = Record<WeightKey, number>;

const steps = ["Scope", "Method", "Objective", "Solver", "Validate", "Run"];
const algorithms: Array<{ description: string; label: string; value: ScheduleAlgorithm }> = [
  { value: "FCFS", label: "FCFS", description: "Release-order baseline with deterministic ties." },
  { value: "SPT", label: "SPT", description: "Shortest processing time dispatching baseline." },
  { value: "EDD", label: "EDD", description: "Earliest due date dispatching baseline." },
  {
    value: "CRITICAL_RATIO",
    label: "Critical ratio",
    description: "Urgency relative to remaining work.",
  },
  {
    value: "CP_SAT",
    label: "Machine optimiser",
    description: "CP-SAT optimisation without the human-first preset.",
  },
  {
    value: "HUMAN_CENTRIC_OPTIMIZED",
    label: "Human-centred optimiser",
    description: "CP-SAT with explicit human and delivery terms.",
  },
];
const objectiveModes: Array<{ label: string; value: ObjectiveMode }> = [
  { value: "DELIVERY_FIRST", label: "Delivery first" },
  { value: "HUMAN_FIRST", label: "Worker first" },
  { value: "COST_FIRST", label: "Cost first" },
  { value: "BALANCED", label: "Balanced" },
  { value: "RECOVERY", label: "Recovery" },
  { value: "CUSTOM", label: "Custom" },
];
const weightLabels: Record<WeightKey, string> = {
  makespan: "Makespan",
  weightedTardiness: "Weighted tardiness",
  setup: "Setup",
  workloadImbalance: "Workload imbalance",
  overtime: "Overtime",
  riskExposureExcess: "Risk exposure excess",
  scheduleInstability: "Schedule instability",
};
const presets: Record<ObjectiveMode, Weights> = {
  BALANCED: {
    makespan: 15,
    weightedTardiness: 30,
    setup: 10,
    workloadImbalance: 10,
    overtime: 15,
    riskExposureExcess: 10,
    scheduleInstability: 10,
  },
  DELIVERY_FIRST: {
    makespan: 20,
    weightedTardiness: 50,
    setup: 10,
    workloadImbalance: 5,
    overtime: 5,
    riskExposureExcess: 5,
    scheduleInstability: 5,
  },
  HUMAN_FIRST: {
    makespan: 5,
    weightedTardiness: 15,
    setup: 5,
    workloadImbalance: 25,
    overtime: 20,
    riskExposureExcess: 25,
    scheduleInstability: 5,
  },
  COST_FIRST: {
    makespan: 10,
    weightedTardiness: 20,
    setup: 20,
    workloadImbalance: 5,
    overtime: 25,
    riskExposureExcess: 5,
    scheduleInstability: 15,
  },
  RECOVERY: {
    makespan: 5,
    weightedTardiness: 20,
    setup: 5,
    workloadImbalance: 5,
    overtime: 10,
    riskExposureExcess: 5,
    scheduleInstability: 50,
  },
  CUSTOM: {
    makespan: 15,
    weightedTardiness: 30,
    setup: 10,
    workloadImbalance: 10,
    overtime: 15,
    riskExposureExcess: 10,
    scheduleInstability: 10,
  },
};

function localDateTime(date = new Date()): string {
  const adjusted = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return adjusted.toISOString().slice(0, 16);
}

export function ScheduleWizard({
  factoryId,
  orderLabels,
  orders,
}: {
  factoryId: string;
  orderLabels: Readonly<Record<string, string>>;
  orders: ReleasedOrderOption[];
}) {
  const router = useRouter();
  const [algorithm, setAlgorithm] = useState<ScheduleAlgorithm>("HUMAN_CENTRIC_OPTIMIZED");
  const [error, setError] = useState<string[]>([]);
  const [horizonMinutes, setHorizonMinutes] = useState(5 * 24 * 60);
  const [isRunning, setIsRunning] = useState(false);
  const [isValidating, setIsValidating] = useState(false);
  const [mode, setMode] = useState<ObjectiveMode>("BALANCED");
  const [name, setName] = useState(`Production plan ${new Date().toISOString().slice(0, 10)}`);
  const [planningStart, setPlanningStart] = useState(localDateTime());
  const [randomSeed, setRandomSeed] = useState(12345);
  const [searchWorkers, setSearchWorkers] = useState(2);
  const [selectedOrders, setSelectedOrders] = useState<string[]>(orders.map((order) => order.id));
  const [step, setStep] = useState(0);
  const [stopAfterFirst, setStopAfterFirst] = useState(false);
  const [timeLimit, setTimeLimit] = useState(20);
  const [validation, setValidation] = useState<ScheduleValidation | null>(null);
  const [validatedPayload, setValidatedPayload] = useState("");
  const [weights, setWeights] = useState<Weights>(presets.BALANCED);

  const weightTotal = Object.values(weights).reduce((total, value) => total + value, 0);
  const payload = useMemo<ScheduleCreateRequest>(
    () => ({
      name: name.trim(),
      orderIds: selectedOrders,
      planningStartUtc: new Date(planningStart).toISOString(),
      horizonMinutes,
      algorithm,
      objective: { mode, weights },
      solver: {
        logSearchProgress: false,
        randomSeed,
        searchWorkers,
        stopAfterFirstFeasible: stopAfterFirst,
        timeLimitSeconds: timeLimit,
      },
    }),
    [
      algorithm,
      horizonMinutes,
      mode,
      name,
      planningStart,
      randomSeed,
      searchWorkers,
      selectedOrders,
      stopAfterFirst,
      timeLimit,
      weights,
    ],
  );
  const payloadFingerprint = JSON.stringify(payload);
  const currentValidation =
    validation && validatedPayload === payloadFingerprint ? validation : null;

  function selectMode(nextMode: ObjectiveMode) {
    setMode(nextMode);
    if (nextMode !== "CUSTOM") setWeights(presets[nextMode]);
  }

  function toggleOrder(orderId: string) {
    setSelectedOrders((current) =>
      current.includes(orderId) ? current.filter((id) => id !== orderId) : [...current, orderId],
    );
  }

  async function validate() {
    setStep(4);
    setError([]);
    setIsValidating(true);
    setValidation(null);
    try {
      const response = await apiRequestWithSession<ApiEnvelope<ScheduleValidation>>(
        `factories/${factoryId}/schedules/validate`,
        { body: payload, method: "POST", timeoutMs: 30_000 },
      );
      setValidation(response.data);
      setValidatedPayload(payloadFingerprint);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? failureBullets(caught, "Schedule validation", orderLabels)
          : [
              "Validation could not be completed because of an unexpected error. If this keeps happening, contact your factory administrator.",
            ],
      );
    } finally {
      setIsValidating(false);
    }
  }

  async function runSchedule() {
    if (!currentValidation) return;
    setError([]);
    setIsRunning(true);
    try {
      const response = await apiRequestWithSession<ApiEnvelope<ScheduleExecution>>(
        `factories/${factoryId}/schedules`,
        {
          body: payload,
          idempotencyKey: crypto.randomUUID(),
          method: "POST",
          timeoutMs: (timeLimit + 45) * 1000,
        },
      );
      router.push(`/schedules/${response.data.run.id}`);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? failureBullets(caught, "The schedule run", orderLabels)
          : [
              "The schedule run failed because of an unexpected error. If this keeps happening, contact your factory administrator.",
            ],
      );
      setIsRunning(false);
    }
  }

  const scopeValid =
    name.trim().length > 0 &&
    selectedOrders.length > 0 &&
    horizonMinutes > 0 &&
    planningStart.length > 0;

  return (
    <section className="wizard-shell">
      <ol className="wizard-progress" aria-label="Schedule creation progress">
        {steps.map((label, index) => (
          <li
            aria-current={step === index ? "step" : undefined}
            className={index < step ? "complete" : step === index ? "current" : ""}
            key={label}
          >
            <span>{index < step ? <Check aria-hidden="true" /> : index + 1}</span>
            {label}
          </li>
        ))}
      </ol>

      <div className="panel wizard-panel">
        {step === 0 ? (
          <div className="wizard-section">
            <div className="wizard-heading">
              <p className="page-kicker">Step 1 of 6</p>
              <h2>Define the planning scope</h2>
              <p>Only released orders can enter a canonical scheduling snapshot.</p>
            </div>
            <div className="form-grid">
              <label className="form-field">
                Run name
                <input
                  aria-label="Run name"
                  value={name}
                  maxLength={160}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <label className="form-field">
                Planning start
                <input
                  aria-label="Planning start"
                  type="datetime-local"
                  value={planningStart}
                  onChange={(event) => setPlanningStart(event.target.value)}
                />
              </label>
              <label className="form-field">
                Horizon (minutes)
                <input
                  aria-label="Horizon minutes"
                  min={1}
                  max={10080}
                  type="number"
                  value={horizonMinutes}
                  onChange={(event) => setHorizonMinutes(event.target.valueAsNumber)}
                />
                <small className="field-help">Maximum 10,080 minutes (seven days).</small>
              </label>
            </div>
            <fieldset className="order-picker">
              <legend>Released orders</legend>
              {orders.length ? (
                orders.map((order) => (
                  <label className="order-choice" key={order.id}>
                    <input
                      checked={selectedOrders.includes(order.id)}
                      onChange={() => toggleOrder(order.id)}
                      type="checkbox"
                    />
                    <span>
                      <strong>{order.code}</strong>
                      <small>
                        Qty {order.quantity} · P{order.priority} · due{" "}
                        {new Date(order.dueAt).toLocaleString()}
                      </small>
                    </span>
                  </label>
                ))
              ) : (
                <EmptyState
                  description="Release an order before creating a schedule."
                  title="No released orders."
                />
              )}
            </fieldset>
          </div>
        ) : null}

        {step === 1 ? (
          <div className="wizard-section">
            <div className="wizard-heading">
              <p className="page-kicker">Step 2 of 6</p>
              <h2>Choose a scheduling method</h2>
              <p>
                Baselines provide transparent comparators; optimisers search a bounded feasible
                space.
              </p>
            </div>
            <div className="method-grid" role="radiogroup" aria-label="Scheduling method">
              {algorithms.map((item) => (
                <label
                  className={algorithm === item.value ? "method-card selected" : "method-card"}
                  key={item.value}
                >
                  <input
                    checked={algorithm === item.value}
                    name="algorithm"
                    onChange={() => setAlgorithm(item.value)}
                    type="radio"
                  />
                  <strong>{item.label}</strong>
                  <span>{item.description}</span>
                </label>
              ))}
            </div>
          </div>
        ) : null}

        {step === 2 ? (
          <div className="wizard-section">
            <div className="wizard-heading">
              <p className="page-kicker">Step 3 of 6</p>
              <h2>Set the objective</h2>
              <p>
                Weights are persisted with the run. Schedule instability is zero for a new plan.
              </p>
            </div>
            <div className="objective-modes" role="radiogroup" aria-label="Objective mode">
              {objectiveModes.map((item) => (
                <label className={mode === item.value ? "selected" : ""} key={item.value}>
                  <input
                    checked={mode === item.value}
                    name="objective"
                    onChange={() => selectMode(item.value)}
                    type="radio"
                  />
                  {item.label}
                </label>
              ))}
            </div>
            <div className="weight-editor">
              {Object.entries(weightLabels).map(([key, label]) => (
                <label key={key}>
                  <span>
                    {label}
                    <strong>{weights[key as WeightKey]}%</strong>
                  </span>
                  <input
                    aria-label={`${label} weight`}
                    min={0}
                    max={100}
                    onChange={(event) => {
                      setMode("CUSTOM");
                      setWeights((current) => ({ ...current, [key]: event.target.valueAsNumber }));
                    }}
                    type="range"
                    value={weights[key as WeightKey]}
                  />
                </label>
              ))}
            </div>
            <p
              className={weightTotal === 100 ? "weight-total valid" : "weight-total invalid"}
              role="status"
            >
              Weight total: <strong>{weightTotal}%</strong>{" "}
              {weightTotal === 100 ? "— ready" : "— must equal 100%"}
            </p>
          </div>
        ) : null}

        {step === 3 ? (
          <div className="wizard-section">
            <div className="wizard-heading">
              <p className="page-kicker">Step 4 of 6</p>
              <h2>Bound the solver</h2>
              <p>The seed, time limit, and search parallelism are stored for reproducibility.</p>
            </div>
            <div className="form-grid form-grid-four">
              <label className="form-field">
                Time limit (seconds)
                <input
                  aria-label="Time limit seconds"
                  min={1}
                  max={300}
                  type="number"
                  value={timeLimit}
                  onChange={(event) => setTimeLimit(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                Random seed
                <input
                  aria-label="Random seed"
                  min={0}
                  type="number"
                  value={randomSeed}
                  onChange={(event) => setRandomSeed(event.target.valueAsNumber)}
                />
              </label>
              <label className="form-field">
                Search workers
                <input
                  aria-label="Search workers"
                  min={1}
                  max={16}
                  type="number"
                  value={searchWorkers}
                  onChange={(event) => setSearchWorkers(event.target.valueAsNumber)}
                />
                <small className="field-help">
                  Use one worker for the strongest repeatability.
                </small>
              </label>
            </div>
            <label className="checkbox-row">
              <input
                checked={searchWorkers === 1}
                onChange={(event) => setSearchWorkers(event.target.checked ? 1 : 2)}
                type="checkbox"
              />
              Research mode: single search worker
            </label>
            <label className="checkbox-row">
              <input
                checked={stopAfterFirst}
                onChange={(event) => setStopAfterFirst(event.target.checked)}
                type="checkbox"
              />
              Stop after the first feasible solution
            </label>
          </div>
        ) : null}

        {step === 4 ? (
          <div className="wizard-section">
            <div className="wizard-heading">
              <p className="page-kicker">Step 5 of 6</p>
              <h2>Validate the canonical snapshot</h2>
              <p>This is a backend validation result; no schedule run has been created yet.</p>
            </div>
            {isValidating ? (
              <div className="solve-state" role="status">
                <LoaderCircle aria-hidden="true" className="spin" />
                <div>
                  <strong>Building and validating the immutable problem snapshot…</strong>
                  <p>
                    Checking released routes, calendars, qualifications, candidate pairs, and
                    limits.
                  </p>
                </div>
              </div>
            ) : null}
            {currentValidation ? (
              <div className="validation-success">
                <ShieldCheck aria-hidden="true" />
                <div>
                  <strong>Validation passed</strong>
                  <p>
                    {currentValidation.operationCount} operations ·{" "}
                    {currentValidation.candidateCount} eligible machine-worker candidates
                  </p>
                </div>
              </div>
            ) : null}
            {currentValidation?.warnings?.length ? (
              <DiagnosticPanel
                diagnostics={currentValidation.warnings.map((item) =>
                  displayDiagnostic(item, orderLabels),
                )}
                title="Validation warnings"
                variant="warning"
              />
            ) : null}
            <DiagnosticPanel diagnostics={error} title="Validation is blocked" />
          </div>
        ) : null}

        {step === 5 ? (
          <div className="wizard-section">
            <div className="wizard-heading">
              <p className="page-kicker">Step 6 of 6</p>
              <h2>Confirm and run</h2>
              <p>
                The API reads and commits separately; it does not hold a database transaction during
                solver execution.
              </p>
            </div>
            <dl className="confirmation-grid">
              <div>
                <dt>Name</dt>
                <dd>{name}</dd>
              </div>
              <div>
                <dt>Scope</dt>
                <dd>
                  {selectedOrders.length} orders · {horizonMinutes} minutes
                </dd>
              </div>
              <div>
                <dt>Method</dt>
                <dd>{labelAlgorithm(algorithm)}</dd>
              </div>
              <div>
                <dt>Objective</dt>
                <dd>{labelObjective(mode)}</dd>
              </div>
              <div>
                <dt>Solver</dt>
                <dd>
                  {timeLimit}s · seed {randomSeed} · {searchWorkers} worker
                  {searchWorkers === 1 ? "" : "s"}
                </dd>
              </div>
            </dl>
            {isRunning ? (
              <div className="solve-state" role="status">
                <LoaderCircle aria-hidden="true" className="spin" />
                <div>
                  <strong>Backend schedule request in progress</strong>
                  <p>
                    The backend builds the snapshot, solves, independently validates the result, and
                    then persists the final evidence. Live sub-stage telemetry is not available.
                  </p>
                </div>
              </div>
            ) : null}
            <DiagnosticPanel diagnostics={error} title="The run could not complete" />
          </div>
        ) : null}

        <footer className="wizard-actions">
          <button
            className="secondary-button"
            disabled={step === 0 || isRunning || isValidating}
            onClick={() => {
              setError([]);
              setStep((current) => current - 1);
            }}
            type="button"
          >
            <ArrowLeft aria-hidden="true" /> Back
          </button>
          {step < 3 ? (
            <button
              className="primary-button"
              disabled={(step === 0 && !scopeValid) || (step === 2 && weightTotal !== 100)}
              onClick={() => setStep((current) => current + 1)}
              type="button"
            >
              Continue <ArrowRight aria-hidden="true" />
            </button>
          ) : null}
          {step === 3 ? (
            <button
              className="primary-button"
              disabled={timeLimit < 1 || randomSeed < 0 || searchWorkers < 1}
              onClick={validate}
              type="button"
            >
              Validate snapshot <ShieldCheck aria-hidden="true" />
            </button>
          ) : null}
          {step === 4 && currentValidation ? (
            <button className="primary-button" onClick={() => setStep(5)} type="button">
              Review run <ArrowRight aria-hidden="true" />
            </button>
          ) : null}
          {step === 4 && !isValidating && !currentValidation ? (
            <button className="primary-button" onClick={validate} type="button">
              Retry validation <ShieldCheck aria-hidden="true" />
            </button>
          ) : null}
          {step === 5 ? (
            <button
              className="primary-button"
              disabled={isRunning || !currentValidation}
              onClick={runSchedule}
              type="button"
            >
              {isRunning ? "Running…" : "Run schedule"} <Play aria-hidden="true" />
            </button>
          ) : null}
        </footer>
      </div>
    </section>
  );
}
