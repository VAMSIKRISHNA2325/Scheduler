import type { components } from "@/lib/api/generated/schema";
import { asRecord } from "@/lib/api/diagnostics";

export { asRecord, displayDiagnostic } from "@/lib/api/diagnostics";

export type ScheduleRun = components["schemas"]["ScheduleRunSummary"];
export type ScheduleDetail = components["schemas"]["ScheduleRunDetail"];
export type ScheduleOperation = components["schemas"]["PersistedOperation"];
export type ScheduleMetrics = components["schemas"]["ScheduleMetrics"];
export type ScheduleComparisonData = components["schemas"]["ScheduleComparison"];
export type ScheduleValidation = components["schemas"]["ScheduleValidationResult"];
export type ScheduleCreateRequest = components["schemas"]["ScheduleCreateRequest"];
export type ScheduleExecution = components["schemas"]["ScheduleExecutionResult"];
export type ScheduleAlgorithm = components["schemas"]["ScheduleAlgorithm"];
export type ObjectiveMode = components["schemas"]["ObjectiveMode"];

export interface ScheduleLabels {
  machines: Record<string, string>;
  orders: Record<string, string>;
  workers: Record<string, string>;
}

export interface LabelledResource {
  code: string;
  id: string;
  name: string;
}

export function buildScheduleLabels({
  machines,
  orders,
  workers,
}: {
  machines: readonly LabelledResource[];
  orders: readonly LabelledResource[];
  workers: readonly LabelledResource[];
}): ScheduleLabels {
  return {
    machines: Object.fromEntries(machines.map((item) => [item.id, `${item.code} · ${item.name}`])),
    orders: Object.fromEntries(orders.map((item) => [item.id, item.code])),
    workers: Object.fromEntries(workers.map((item) => [item.id, `${item.code} · ${item.name}`])),
  };
}

export interface TimelineMarker {
  end: number | null;
  kind:
    | "CURRENT_TIME"
    | "MACHINE_BREAKDOWN"
    | "PLANNED_MAINTENANCE"
    | "WORKER_ABSENCE"
    | "MATERIAL_DELAY"
    | "URGENT_ORDER"
    | "REWORK";
  resourceId: string | null;
  resourceType: "machine" | "worker" | null;
  start: number;
}

export interface ApiEnvelope<T> {
  data: T;
}

export const finalSuccessStatuses = new Set(["OPTIMAL", "FEASIBLE"]);

export function labelAlgorithm(value: string): string {
  return (
    {
      CP_SAT: "CP-SAT machine optimiser",
      MACHINE_OPTIMIZED: "CP-SAT machine optimiser",
      HUMAN_CENTRIC_OPTIMIZED: "Human-centred optimiser",
      CRITICAL_RATIO: "Critical ratio",
      FCFS: "FCFS",
      SPT: "SPT",
      EDD: "EDD",
      LOCAL_REPAIR: "Local repair",
      FREEZE_WINDOW_REPAIR: "Freeze-window repair",
      FULL_RESCHEDULE: "Full reschedule",
    }[value] ?? value.replaceAll("_", " ")
  );
}

export function labelObjective(value: string): string {
  return (
    {
      DELIVERY: "Delivery first",
      DELIVERY_FIRST: "Delivery first",
      WORKER: "Worker first",
      HUMAN_FIRST: "Worker first",
      COST: "Cost first",
      COST_FIRST: "Cost first",
      BALANCED: "Balanced",
      RECOVERY: "Recovery",
      CUSTOM: "Custom",
    }[value] ?? value.replaceAll("_", " ")
  );
}

export function formatMinutes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const sign = value < 0 ? "−" : "";
  const absolute = Math.abs(Math.round(value));
  const hours = Math.floor(absolute / 60);
  const minutes = absolute % 60;
  return hours ? `${sign}${hours}h ${minutes.toString().padStart(2, "0")}m` : `${sign}${minutes}m`;
}

export function formatBasisPoints(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${(value / 100).toFixed(1)}%`;
}

export function formatPaise(value: number | null | undefined): string {
  return value === null || value === undefined
    ? "—"
    : new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
      }).format(value / 100);
}

export function minuteToUtc(planningStart: string, minute: number): string {
  return new Date(new Date(planningStart).getTime() + minute * 60_000).toISOString();
}

export function formatMinuteInTimezone(
  planningStart: string,
  minute: number,
  timezone: string,
): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    hour: "2-digit",
    hour12: false,
    minute: "2-digit",
    month: "short",
    timeZone: timezone,
  }).format(new Date(minuteToUtc(planningStart, minute)));
}

export function objectiveProvenance(detail: ScheduleDetail): Record<string, unknown> | null {
  const diagnostics = asRecord(detail.diagnostics);
  return asRecord(diagnostics?.objectiveProvenance);
}

export function scheduleTimelineMarkers(detail: ScheduleDetail): TimelineMarker[] {
  const parameters = asRecord(detail.parameters);
  if (!parameters) return [];
  const markers: TimelineMarker[] = [];
  if (typeof parameters.currentMinute === "number" && Number.isFinite(parameters.currentMinute)) {
    markers.push({
      end: null,
      kind: "CURRENT_TIME",
      resourceId: null,
      resourceType: null,
      start: parameters.currentMinute,
    });
  }
  if (!Array.isArray(parameters.disruptions)) return markers;
  for (const value of parameters.disruptions) {
    const disruption = asRecord(value);
    if (!disruption || typeof disruption.startMinute !== "number") continue;
    const kind = disruption.type;
    if (
      kind !== "MACHINE_BREAKDOWN" &&
      kind !== "PLANNED_MAINTENANCE" &&
      kind !== "WORKER_ABSENCE" &&
      kind !== "MATERIAL_DELAY" &&
      kind !== "URGENT_ORDER" &&
      kind !== "REWORK"
    )
      continue;
    const machineId = typeof disruption.machineId === "string" ? disruption.machineId : null;
    const workerId = typeof disruption.workerId === "string" ? disruption.workerId : null;
    markers.push({
      end: typeof disruption.endMinute === "number" ? disruption.endMinute : null,
      kind,
      resourceId: machineId ?? workerId,
      resourceType: machineId ? "machine" : workerId ? "worker" : null,
      start: disruption.startMinute,
    });
  }
  return markers.sort(
    (left, right) => left.start - right.start || left.kind.localeCompare(right.kind),
  );
}

export interface OperationDifference {
  after: ScheduleOperation | null;
  before: ScheduleOperation | null;
  change: string;
  operationId: string;
  runId: string;
}

export function operationDifferences(
  reference: ScheduleDetail,
  comparisonRuns: ScheduleDetail[],
): OperationDifference[] {
  const baseline = new Map(
    reference.operations.map((operation) => [operation.operationId, operation]),
  );
  const differences: OperationDifference[] = [];
  for (const run of comparisonRuns) {
    const current = new Map(run.operations.map((operation) => [operation.operationId, operation]));
    const operationIds = [...new Set([...baseline.keys(), ...current.keys()])].sort();
    for (const operationId of operationIds) {
      const before = baseline.get(operationId) ?? null;
      const after = current.get(operationId) ?? null;
      if (!before) {
        differences.push({
          after,
          before,
          change: "Only present in this run",
          operationId,
          runId: run.id,
        });
      } else if (!after) {
        differences.push({
          after,
          before,
          change: "Absent from this run",
          operationId,
          runId: run.id,
        });
      } else {
        const changes = [
          before.start === after.start
            ? null
            : `start ${after.start - before.start >= 0 ? "+" : ""}${after.start - before.start}m`,
          before.machineId === after.machineId ? null : "machine changed",
          before.workerId === after.workerId ? null : "worker changed",
        ].filter((item): item is string => Boolean(item));
        if (changes.length)
          differences.push({
            after,
            before,
            change: changes.join(", "),
            operationId,
            runId: run.id,
          });
      }
    }
  }
  return differences;
}

export function comparisonStatements(runs: ScheduleRun[]): string[] {
  if (runs.length < 2) return [];
  const withMetrics = runs.filter((run) => run.metrics);
  if (!withMetrics.length) return ["No completed metric set is available for these runs."];
  const definitions: Array<
    [keyof ScheduleMetrics, string, "min" | "max", (value: number) => string]
  > = [
    ["makespanMinutes", "makespan", "min", formatMinutes],
    ["onTimeRateBp", "on-time rate", "max", formatBasisPoints],
    ["totalExactOvertimeMinutes", "exact overtime", "min", formatMinutes],
    ["totalEstimatedCostPaise", "estimated cost", "min", formatPaise],
  ];
  return definitions.map(([key, label, direction, formatter]) => {
    const values = withMetrics.map((run) => ({ run, value: Number(run.metrics?.[key] ?? 0) }));
    const target =
      direction === "min"
        ? Math.min(...values.map((item) => item.value))
        : Math.max(...values.map((item) => item.value));
    const names = values.filter((item) => item.value === target).map((item) => item.run.name);
    return `${direction === "min" ? "Lowest" : "Highest"} measured ${label}: ${formatter(target)} — ${names.join(", ")}.`;
  });
}
