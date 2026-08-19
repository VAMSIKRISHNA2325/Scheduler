"use client";

import type { Config, Data, Layout } from "plotly.js";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { EmptyState } from "@/components/feedback/empty-state";

import {
  formatBasisPoints,
  formatMinuteInTimezone,
  formatMinutes,
  minuteToUtc,
  type ScheduleLabels,
  type ScheduleMetrics,
  type ScheduleOperation,
  type TimelineMarker,
} from "./schedule-model";

const MINUTES_PER_DAY = 24 * 60;

type TimelineScale = "DAYS" | "HOURS";

interface PlanningDay {
  end: number;
  index: number;
  label: string;
  start: number;
}

interface TimelineAxis {
  description: string;
  minorDtick: number;
  range: [number, number];
  tickangle: number;
  ticktext: string[];
  tickvals: number[];
  title: string;
}

function formatPlanningDate(planningStartAt: string, minute: number, timezone: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    timeZone: timezone,
    weekday: "short",
  }).format(new Date(minuteToUtc(planningStartAt, minute)));
}

function formatPlanningHour(planningStartAt: string, minute: number, timezone: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    hour12: false,
    minute: "2-digit",
    timeZone: timezone,
  }).format(new Date(minuteToUtc(planningStartAt, minute)));
}

export function buildPlanningDays(
  horizonMinutes: number,
  planningStartAt: string,
  timezone: string,
): PlanningDay[] {
  const safeHorizon = Math.max(1, horizonMinutes);
  return Array.from({ length: Math.ceil(safeHorizon / MINUTES_PER_DAY) }, (_, index) => {
    const start = index * MINUTES_PER_DAY;
    return {
      end: Math.min(safeHorizon, start + MINUTES_PER_DAY),
      index,
      label: `Day ${index + 1} \u00b7 ${formatPlanningDate(planningStartAt, start, timezone)}`,
      start,
    };
  });
}

export function buildTimelineAxis({
  horizonMinutes,
  planningDay,
  planningDays,
  planningStartAt,
  scale,
  timezone,
}: {
  horizonMinutes: number;
  planningDay: PlanningDay;
  planningDays: PlanningDay[];
  planningStartAt: string;
  scale: TimelineScale;
  timezone: string;
}): TimelineAxis {
  if (scale === "HOURS") {
    const tickvals = Array.from(
      { length: Math.floor((planningDay.end - planningDay.start) / 60) + 1 },
      (_, index) => planningDay.start + index * 60,
    );
    return {
      description: `${planningDay.label}, shown hour by hour`,
      minorDtick: 30,
      range: [planningDay.start, planningDay.end],
      tickangle: -45,
      ticktext: tickvals.map((minute) => formatPlanningHour(planningStartAt, minute, timezone)),
      tickvals,
      title: `Hour on Day ${planningDay.index + 1} \u00b7 ${timezone}`,
    };
  }

  const rangeEnd = Math.max(1, horizonMinutes);
  const daysInRange = planningDays.filter((day) => day.start <= rangeEnd);
  return {
    description: `${planningDays.length} planning ${planningDays.length === 1 ? "day" : "days"}, shown as a full-horizon overview`,
    minorDtick: 6 * 60,
    range: [0, Math.max(1, rangeEnd)],
    tickangle: 0,
    ticktext: daysInRange.map((day) => day.label.replace(" \u00b7 ", "<br>")),
    tickvals: daysInRange.map((day) => day.start),
    title: `Planning day \u00b7 ${timezone}`,
  };
}

const palette = [
  "#b6482c",
  "#176b58",
  "#285c91",
  "#97640f",
  "#6e4d91",
  "#26786f",
  "#963f67",
  "#5b7138",
];

const markerLabels: Record<TimelineMarker["kind"], string> = {
  CURRENT_TIME: "Recovery point",
  MACHINE_BREAKDOWN: "Machine breakdown",
  MATERIAL_DELAY: "Material ready",
  PLANNED_MAINTENANCE: "Planned maintenance",
  REWORK: "Rework released",
  URGENT_ORDER: "Urgent order released",
  WORKER_ABSENCE: "Worker absence",
};

interface OperationPoint {
  ariaLabel: string;
  curveNumber: number;
  pointNumber: number;
}

function operationChanged(operation: ScheduleOperation): boolean {
  return Boolean(
    operation.machineChanged ||
    operation.workerChanged ||
    (operation.startShiftMinutes !== null &&
      operation.startShiftMinutes !== undefined &&
      operation.startShiftMinutes !== 0),
  );
}

function operationState(operation: ScheduleOperation): "changed" | "frozen" | "preserved" {
  if (operationChanged(operation)) return "changed";
  return operation.reasonCodes?.includes("FREEZE_WINDOW") ? "frozen" : "preserved";
}

function operationStateLabel(operation: ScheduleOperation): string {
  return operationState(operation) === "changed"
    ? "changed assignment"
    : operationState(operation) === "frozen"
      ? "frozen by the recovery window"
      : "preserved assignment";
}

function operationPhaseAriaLabel(
  operation: ScheduleOperation,
  phase: "processing" | "setup",
  labels: ScheduleLabels,
  planningStartAt: string,
  timezone: string,
): string {
  const order = labels.orders[operation.orderId] ?? operation.orderId;
  const machine = labels.machines[operation.machineId] ?? operation.machineId;
  const worker = labels.workers[operation.workerId] ?? operation.workerId;
  const processingStart = Math.min(operation.end, operation.start + operation.setupMinutes);
  if (phase === "setup") {
    return `${order}, operation ${operation.sequenceNo} setup phase, ${machine}, ${worker}, setup starts ${formatMinuteInTimezone(planningStartAt, operation.start, timezone)}, processing starts ${formatMinuteInTimezone(planningStartAt, processingStart, timezone)}, setup ${operation.setupMinutes} minutes, ${operationStateLabel(operation)}.`;
  }
  return `${order}, operation ${operation.sequenceNo} processing phase, ${machine}, ${worker}, processing starts ${formatMinuteInTimezone(planningStartAt, processingStart, timezone)}, ends ${formatMinuteInTimezone(planningStartAt, operation.end, timezone)}, processing ${operation.processingMinutes} minutes, risk ${operation.riskScore}, ${operationStateLabel(operation)}.`;
}

export function buildOperationTraces(
  operations: ScheduleOperation[],
  labels: ScheduleLabels,
  perspective: "machine" | "worker",
  planningStartAt: string,
  timezone: string,
): { points: OperationPoint[]; traces: Data[] } {
  const orderIds = [...new Set(operations.map((operation) => operation.orderId))].sort();
  const points: OperationPoint[] = [];
  const groups = orderIds.flatMap((orderId, orderIndex) => {
    const orderOperations = operations
      .filter((operation) => operation.orderId === orderId)
      .sort((left, right) => left.start - right.start || left.sequenceNo - right.sequenceNo);
    return (["preserved", "frozen", "changed"] as const)
      .map((state) => ({
        color: palette[orderIndex % palette.length] ?? "#176b58",
        items: orderOperations.filter((operation) => operationState(operation) === state),
        orderId,
        state,
      }))
      .filter((group) => group.items.length > 0)
      .map((group, groupIndex) => ({ ...group, showLegend: groupIndex === 0 }));
  });
  const traces: Data[] = [];
  groups.forEach((group) => {
    const { color, items, orderId, showLegend, state } = group;
    const setupItems = items.filter((operation) => operation.setupMinutes > 0);
    if (setupItems.length) {
      const curveNumber = traces.length;
      setupItems.forEach((operation, pointNumber) => {
        points.push({
          ariaLabel: operationPhaseAriaLabel(operation, "setup", labels, planningStartAt, timezone),
          curveNumber,
          pointNumber,
        });
      });
      traces.push({
        base: setupItems.map((operation) => operation.start),
        customdata: setupItems.map((operation) => [
          labels.orders[operation.orderId] ?? operation.orderId,
          operation.sequenceNo,
          labels.machines[operation.machineId] ?? operation.machineId,
          labels.workers[operation.workerId] ?? operation.workerId,
          formatMinuteInTimezone(planningStartAt, operation.start, timezone),
          formatMinuteInTimezone(
            planningStartAt,
            Math.min(operation.end, operation.start + operation.setupMinutes),
            timezone,
          ),
          operation.setupMinutes,
          state === "changed" ? "Changed" : state === "frozen" ? "Frozen" : "Preserved",
        ]),
        hovertemplate:
          "<b>%{customdata[0]} · Operation %{customdata[1]} · setup</b><br>Machine %{customdata[2]}<br>Worker %{customdata[3]}<br>Setup starts %{customdata[4]}<br>Processing starts %{customdata[5]}<br>Setup %{customdata[6]}m · <b>%{customdata[7]}</b><extra></extra>",
        legendgroup: orderId,
        marker: {
          color: "#d9d5ca",
          line: { color: "#5e665f", width: 1.2 },
          pattern: { shape: "|", solidity: 0.3 },
        },
        name: `${labels.orders[orderId] ?? orderId} setup`,
        orientation: "h",
        showlegend: false,
        text: setupItems.map(() => "SETUP"),
        textfont: { color: "#263c36", size: 9 },
        textposition: "inside",
        type: "bar",
        x: setupItems.map((operation) =>
          Math.min(operation.setupMinutes, operation.end - operation.start),
        ),
        y: setupItems.map((operation) =>
          perspective === "machine"
            ? (labels.machines[operation.machineId] ?? operation.machineId)
            : (labels.workers[operation.workerId] ?? operation.workerId),
        ),
      } as Data);
    }

    const processingItems = items.filter(
      (operation) => operation.end > operation.start + operation.setupMinutes,
    );
    if (!processingItems.length) return;
    const curveNumber = traces.length;
    processingItems.forEach((operation, pointNumber) => {
      points.push({
        ariaLabel: operationPhaseAriaLabel(
          operation,
          "processing",
          labels,
          planningStartAt,
          timezone,
        ),
        curveNumber,
        pointNumber,
      });
    });
    traces.push({
      base: processingItems.map((operation) => operation.start + operation.setupMinutes),
      customdata: processingItems.map((operation) => [
        labels.orders[operation.orderId] ?? operation.orderId,
        operation.sequenceNo,
        labels.machines[operation.machineId] ?? operation.machineId,
        labels.workers[operation.workerId] ?? operation.workerId,
        formatMinuteInTimezone(planningStartAt, operation.start + operation.setupMinutes, timezone),
        formatMinuteInTimezone(planningStartAt, operation.end, timezone),
        operation.processingMinutes,
        operation.riskScore,
        state === "changed" ? "Changed" : state === "frozen" ? "Frozen" : "Preserved",
        operation.reasonCodes?.join(", ").replaceAll("_", " ") || "No change reason",
      ]),
      hovertemplate:
        "<b>%{customdata[0]} · Operation %{customdata[1]} · processing</b><br>Machine %{customdata[2]}<br>Worker %{customdata[3]}<br>Processing starts %{customdata[4]}<br>Ends %{customdata[5]}<br>Process %{customdata[6]}m · risk %{customdata[7]}<br><b>%{customdata[8]}</b> · %{customdata[9]}<extra></extra>",
      marker: {
        color,
        line: {
          color: state === "changed" ? "#7f2f1f" : state === "frozen" ? "#285c91" : "#18332d",
          width: state === "preserved" ? 0.8 : 2.5,
        },
        pattern: {
          shape: state === "changed" ? "/" : state === "frozen" ? "." : "",
          solidity: 0.25,
        },
      },
      legendgroup: orderId,
      name: labels.orders[orderId] ?? orderId,
      orientation: "h",
      text: processingItems.map(
        (operation) =>
          `${labels.orders[operation.orderId] ?? operation.orderId} · ${operation.sequenceNo}`,
      ),
      textfont: { color: "#ffffff", size: 11 },
      textposition: "inside",
      type: "bar",
      showlegend: showLegend,
      x: processingItems.map(
        (operation) => operation.end - operation.start - operation.setupMinutes,
      ),
      y: processingItems.map((operation) =>
        perspective === "machine"
          ? (labels.machines[operation.machineId] ?? operation.machineId)
          : (labels.workers[operation.workerId] ?? operation.workerId),
      ),
    } as Data);
  });
  return { points, traces };
}

function markerLabel(marker: TimelineMarker, labels: ScheduleLabels): string {
  const resource =
    marker.resourceType === "machine" && marker.resourceId
      ? labels.machines[marker.resourceId]
      : marker.resourceType === "worker" && marker.resourceId
        ? labels.workers[marker.resourceId]
        : null;
  return `${markerLabels[marker.kind]}${resource ? ` · ${resource}` : ""}`;
}

function WorkerCapacityPanel({
  labels,
  metrics,
}: {
  labels: ScheduleLabels;
  metrics: ScheduleMetrics;
}) {
  const rows = Object.entries(metrics.workerBusyMinutes ?? {}).sort(([left], [right]) =>
    (labels.workers[left] ?? left).localeCompare(labels.workers[right] ?? right),
  );
  return (
    <aside className="capacity-panel" aria-labelledby="capacity-heading">
      <div className="capacity-heading">
        <div>
          <p className="page-kicker">Human capacity</p>
          <h3 id="capacity-heading">Worker load</h3>
        </div>
        <span className="data-chip">{rows.length} workers</span>
      </div>
      {rows.length ? (
        <div className="capacity-table-wrap">
          <table className="capacity-table">
            <thead>
              <tr>
                <th scope="col">Worker and utilization</th>
                <th scope="col">Load evidence</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([workerId, busy]) => {
                const utilization = metrics.workerUtilizationBp?.[workerId];
                const overtime = metrics.workerExactOvertimeMinutes?.[workerId];
                const exposure = metrics.workerExposureIndex?.[workerId];
                const excess = metrics.workerExposureExcess?.[workerId];
                return (
                  <tr key={workerId}>
                    <th scope="row">
                      <span>{labels.workers[workerId] ?? workerId}</span>
                      <span className="capacity-meter" aria-hidden="true">
                        <span
                          style={{
                            width: `${Math.min(100, Math.max(0, (utilization ?? 0) / 100))}%`,
                          }}
                        />
                      </span>
                      <strong>{formatBasisPoints(utilization)}</strong>
                    </th>
                    <td>
                      <span>{formatMinutes(Number(busy))} busy</span>
                      <small className={(overtime ?? 0) > 0 ? "capacity-alert" : undefined}>
                        {overtime === undefined
                          ? "Exact overtime not reported"
                          : overtime > 0
                            ? `${formatMinutes(overtime)} exact overtime`
                            : "No exact overtime"}
                      </small>
                      <small className={(excess ?? 0) > 0 ? "capacity-alert" : undefined}>
                        {exposure === undefined
                          ? "Exposure not reported"
                          : excess === undefined
                            ? `Exposure ${exposure} · limit comparison unavailable`
                            : `Exposure ${exposure} · ${excess > 0 ? `${excess} over limit` : "within limit"}`}
                      </small>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState
          compact
          description="This run did not persist a feasible worker metric breakdown."
          title="No worker load evidence."
        />
      )}
      <p className="capacity-note">
        Utilization is calculated by the backend from availability across this planning horizon.
        Exposure is a scheduling index, not a medical measure.
      </p>
    </aside>
  );
}

export function GanttChart({
  horizonMinutes,
  labels,
  markers = [],
  metrics,
  operations,
  perspective,
  planningStartAt,
  timezone,
}: {
  horizonMinutes: number;
  labels: ScheduleLabels;
  markers?: TimelineMarker[];
  metrics?: ScheduleMetrics | null;
  operations: ScheduleOperation[];
  perspective: "machine" | "worker";
  planningStartAt: string;
  timezone: string;
}) {
  const chartRef = useRef<HTMLDivElement>(null);
  const captionId = useId();
  const [resource, setResource] = useState("ALL");
  const [selectedDayIndex, setSelectedDayIndex] = useState(0);
  const [timelineScale, setTimelineScale] = useState<TimelineScale>("DAYS");
  const planningDays = useMemo(
    () => buildPlanningDays(horizonMinutes, planningStartAt, timezone),
    [horizonMinutes, planningStartAt, timezone],
  );
  const planningDay =
    planningDays[Math.min(selectedDayIndex, planningDays.length - 1)] ?? planningDays[0]!;
  const resources = useMemo(
    () =>
      [
        ...new Set(
          operations.map((operation) =>
            perspective === "machine" ? operation.machineId : operation.workerId,
          ),
        ),
      ].sort((left, right) => {
        const leftLabel = perspective === "machine" ? labels.machines[left] : labels.workers[left];
        const rightLabel =
          perspective === "machine" ? labels.machines[right] : labels.workers[right];
        return (leftLabel ?? left).localeCompare(rightLabel ?? right);
      }),
    [labels.machines, labels.workers, operations, perspective],
  );
  const visible = useMemo(
    () =>
      operations.filter(
        (operation) =>
          resource === "ALL" ||
          (perspective === "machine" ? operation.machineId : operation.workerId) === resource,
      ),
    [operations, perspective, resource],
  );
  const resourceMarkers = useMemo(
    () =>
      markers.filter(
        (marker) =>
          (marker.resourceType === null || marker.resourceType === perspective) &&
          (resource === "ALL" || marker.resourceId === null || marker.resourceId === resource),
      ),
    [markers, perspective, resource],
  );
  const chartOperations = useMemo(
    () =>
      timelineScale === "DAYS"
        ? visible
        : visible.filter(
            (operation) => operation.end > planningDay.start && operation.start < planningDay.end,
          ),
    [planningDay.end, planningDay.start, timelineScale, visible],
  );
  const visibleMarkers = useMemo(
    () =>
      timelineScale === "DAYS"
        ? resourceMarkers
        : resourceMarkers.filter((marker) =>
            marker.end === null
              ? marker.start >= planningDay.start && marker.start < planningDay.end
              : marker.end > planningDay.start && marker.start < planningDay.end,
          ),
    [planningDay.end, planningDay.start, resourceMarkers, timelineScale],
  );
  const changedCount = chartOperations.filter(operationChanged).length;
  const frozenCount = chartOperations.filter(
    (operation) => operationState(operation) === "frozen",
  ).length;
  const visibleResourceCount = new Set(
    chartOperations.map((operation) =>
      perspective === "machine" ? operation.machineId : operation.workerId,
    ),
  ).size;
  const chartStart = chartOperations.length
    ? Math.min(...chartOperations.map((operation) => operation.start))
    : 0;
  const chartEnd = chartOperations.length
    ? Math.max(...chartOperations.map((operation) => operation.end))
    : 0;
  const timelineAxis = useMemo(
    () =>
      buildTimelineAxis({
        horizonMinutes,
        planningDay,
        planningDays,
        planningStartAt,
        scale: timelineScale,
        timezone,
      }),
    [horizonMinutes, planningDay, planningDays, planningStartAt, timelineScale, timezone],
  );

  useEffect(() => {
    const node = chartRef.current;
    if (!node || !chartOperations.length) return;
    let active = true;
    // The print stylesheet hides the sidebar and widens the content column, so the
    // container Plotly last measured on screen is the wrong size for the printed page.
    // Force a resize once the print layout has applied, immediately before the browser
    // captures the page, rather than printing whatever was rendered for the screen width.
    const handleBeforePrint = () => {
      void import("plotly.js-dist-min").then((module) => {
        try {
          module.default.Plots.resize(node);
        } catch {
          // No-op if print is triggered before the initial plot has finished rendering.
        }
      });
    };
    window.addEventListener("beforeprint", handleBeforePrint);
    void import("plotly.js-dist-min").then(async (module) => {
      if (!active) return;
      const Plotly = module.default;
      const PlotlyFocus = Plotly as unknown as {
        Fx: {
          hover: (
            element: HTMLElement,
            points: Array<{ curveNumber: number; pointNumber: number }>,
          ) => void;
          unhover: (element: HTMLElement) => void;
        };
      };
      const { points, traces } = buildOperationTraces(
        chartOperations,
        labels,
        perspective,
        planningStartAt,
        timezone,
      );
      const layout: Partial<Layout> = {
        autosize: true,
        bargap: 0.3,
        barmode: "overlay",
        font: { color: "#13231f", family: "IBM Plex Sans, sans-serif", size: 12 },
        height: Math.max(390, visibleResourceCount * 58 + 155),
        hoverlabel: { bgcolor: "#102a24", bordercolor: "#4f8e7e", font: { color: "#ffffff" } },
        legend: { orientation: "h", x: 0, y: 1.16 },
        margin: { b: 64, l: 184, r: 24, t: 74 },
        paper_bgcolor: "#fffdf8",
        plot_bgcolor: "#f4f2eb",
        showlegend: resources.length <= 10,
        xaxis: {
          fixedrange: false,
          gridcolor: "#d7dad1",
          minor: {
            dtick: timelineAxis.minorDtick,
            gridcolor: "#e9e9e3",
            showgrid: true,
          },
          range: timelineAxis.range,
          tickangle: timelineAxis.tickangle,
          tickmode: "array",
          ticktext: timelineAxis.ticktext,
          tickvals: timelineAxis.tickvals,
          title: { text: timelineAxis.title },
          zeroline: false,
        },
        yaxis: {
          automargin: true,
          categoryorder: "category ascending",
          fixedrange: true,
          title: { text: perspective === "machine" ? "Machine" : "Worker" },
        },
        shapes: visibleMarkers.map((marker) => ({
          fillcolor: marker.end === null ? undefined : "rgba(182, 72, 44, 0.10)",
          line: {
            color: marker.kind === "CURRENT_TIME" ? "#0d6252" : "#a73e28",
            dash: marker.kind === "CURRENT_TIME" ? "dash" : "dot",
            width: marker.kind === "CURRENT_TIME" ? 2.5 : 2,
          },
          type: marker.end === null ? "line" : "rect",
          x0: marker.start,
          x1: marker.end ?? marker.start,
          xref: "x",
          y0: 0,
          y1: 1,
          yref: "paper",
        })) as Layout["shapes"],
        annotations: visibleMarkers.map((marker) => ({
          bgcolor: marker.kind === "CURRENT_TIME" ? "#0d6252" : "#fff3e7",
          bordercolor: marker.kind === "CURRENT_TIME" ? "#0d6252" : "#b6482c",
          borderpad: 4,
          font: { color: marker.kind === "CURRENT_TIME" ? "#ffffff" : "#6d2a1d", size: 10 },
          showarrow: false,
          text: markerLabel(marker, labels),
          x: marker.start,
          xanchor: "left",
          xref: "x",
          y: 1.04,
          yref: "paper",
        })) as Layout["annotations"],
      };
      const config: Partial<Config> = {
        displaylogo: false,
        modeBarButtonsToRemove: ["lasso2d", "select2d"],
        responsive: true,
        scrollZoom: true,
      };
      await Plotly.newPlot(node, traces, layout, config);
      if (!active) return;
      const paths = node.querySelectorAll<SVGPathElement>("g.trace.bars path");
      paths.forEach((path, index) => {
        const point = points[index];
        if (!point) return;
        path.setAttribute("tabindex", "0");
        path.setAttribute("role", "img");
        path.setAttribute("aria-label", point.ariaLabel);
        const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
        title.textContent = point.ariaLabel;
        path.prepend(title);
        path.addEventListener("focus", () => {
          PlotlyFocus.Fx.hover(node, [
            { curveNumber: point.curveNumber, pointNumber: point.pointNumber },
          ]);
        });
        path.addEventListener("blur", () => PlotlyFocus.Fx.unhover(node));
      });
    });
    return () => {
      active = false;
      window.removeEventListener("beforeprint", handleBeforePrint);
      void import("plotly.js-dist-min").then((module) => module.default.purge(node));
    };
  }, [
    chartOperations,
    labels,
    perspective,
    planningStartAt,
    resources.length,
    timelineAxis,
    timezone,
    visibleMarkers,
    visibleResourceCount,
  ]);

  return (
    <section className="gantt-panel production-gantt">
      <header className="production-gantt-heading">
        <div>
          <p className="page-kicker">Resource control board</p>
          <h2>
            {perspective === "machine"
              ? "Machine production timeline"
              : "Worker assignment timeline"}
          </h2>
          <p>
            Plan anchor {formatMinuteInTimezone(planningStartAt, 0, timezone)} · {timezone}
          </p>
        </div>
        <dl className="gantt-summary" aria-label="Visible timeline summary">
          <div>
            <dt>Operations</dt>
            <dd>{chartOperations.length}</dd>
          </div>
          <div>
            <dt>{perspective === "machine" ? "Machines" : "Workers"}</dt>
            <dd>{visibleResourceCount}</dd>
          </div>
          <div>
            <dt>Changed</dt>
            <dd>{changedCount}</dd>
          </div>
          <div>
            <dt>Span</dt>
            <dd>{formatMinutes(Math.max(0, chartEnd - chartStart))}</dd>
          </div>
        </dl>
      </header>
      <div className="chart-toolbar">
        <div className="gantt-toolbar-controls">
          <label>
            Filter {perspective}
            <select
              aria-label={`Filter ${perspective}`}
              value={resource}
              onChange={(event) => setResource(event.target.value)}
            >
              <option value="ALL">All {perspective}s</option>
              {resources.map((id) => (
                <option key={id} value={id}>
                  {perspective === "machine"
                    ? (labels.machines[id] ?? id)
                    : (labels.workers[id] ?? id)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Timeline scale
            <select
              aria-label="Timeline scale"
              value={timelineScale}
              onChange={(event) => setTimelineScale(event.target.value as TimelineScale)}
            >
              <option value="DAYS">Planning days</option>
              <option value="HOURS">Hours on selected day</option>
            </select>
          </label>
          {timelineScale === "HOURS" ? (
            <label>
              Planning day
              <select
                aria-label="Planning day"
                value={planningDay.index}
                onChange={(event) => setSelectedDayIndex(Number(event.target.value))}
              >
                {planningDays.map((day) => (
                  <option key={day.index} value={day.index}>
                    {day.label}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
        <div className="gantt-toolbar-meta">
          <p className="gantt-window-status" role="status">
            {timelineAxis.description}
          </p>
          <div className="gantt-legend" aria-label="Timeline legend">
            <span>
              <i className="legend-swatch setup" aria-hidden="true" /> Setup
            </span>
            <span>
              <i className="legend-swatch preserved" aria-hidden="true" /> Processing · order colour
            </span>
            <span>
              <i className="legend-swatch changed" aria-hidden="true" /> Changed / shifted
            </span>
            {frozenCount ? (
              <span>
                <i className="legend-swatch frozen" aria-hidden="true" /> Freeze-window preserved
              </span>
            ) : null}
            {visibleMarkers.length ? (
              <span>
                <i className="legend-marker" aria-hidden="true" /> Persisted event
              </span>
            ) : null}
          </div>
        </div>
      </div>
      <div className={perspective === "machine" && metrics ? "production-gantt-layout" : undefined}>
        {chartOperations.length ? (
          <figure className="gantt-figure">
            <div
              aria-describedby={captionId}
              aria-label={`${perspective} schedule Gantt chart`}
              className="gantt-canvas"
              ref={chartRef}
              role="group"
            />
            <figcaption id={captionId}>
              {timelineScale === "DAYS"
                ? "Planning days summarize the run; switch to a selected day for hourly detail. "
                : `${planningDay.label} is shown with hourly ticks. `}
              The hatched lead-in is setup; the coloured body begins at the actual processing start.
              Scroll or use the Plotly controls to zoom. Tab reaches each phase; the Operations tab
              contains exact timestamps and minute values.
            </figcaption>
          </figure>
        ) : (
          <EmptyState
            description={
              visible.length
                ? "Choose another planning day or clear the resource filter."
                : "This run has no feasible assignments to chart."
            }
            title={visible.length ? "No operations in this view." : "No scheduled operations."}
          />
        )}
        {perspective === "machine" && metrics ? (
          <WorkerCapacityPanel labels={labels} metrics={metrics} />
        ) : null}
      </div>
    </section>
  );
}
