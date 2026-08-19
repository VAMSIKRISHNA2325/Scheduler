"use client";

import type { Config, Data, Layout } from "plotly.js";
import { useEffect, useId, useRef, useState } from "react";

import { EmptyState } from "@/components/feedback/empty-state";

import {
  formatMinuteInTimezone,
  formatMinutes,
  type ScheduleDetail,
  type ScheduleLabels,
  type ScheduleOperation,
} from "./schedule-model";

interface TimelineItem {
  changed: boolean;
  operation: ScheduleOperation;
  run: "Compared" | "Reference";
  start: number;
  end: number;
}

function runOffset(reference: ScheduleDetail, run: ScheduleDetail): number {
  return Math.round(
    (new Date(run.planningStartAt).getTime() - new Date(reference.planningStartAt).getTime()) /
      60_000,
  );
}

function assignmentChanged(
  before: ScheduleOperation | undefined,
  after: ScheduleOperation,
  reference: ScheduleDetail,
  compared: ScheduleDetail,
): boolean {
  if (!before) return true;
  return (
    before.machineId !== after.machineId ||
    before.workerId !== after.workerId ||
    before.start + runOffset(reference, reference) !==
      after.start + runOffset(reference, compared) ||
    before.end + runOffset(reference, reference) !== after.end + runOffset(reference, compared)
  );
}

function rowLabel(run: TimelineItem["run"], operation: ScheduleOperation, labels: ScheduleLabels) {
  return `${run} · ${labels.machines[operation.machineId] ?? operation.machineId}`;
}

function traceFor(
  name: string,
  items: TimelineItem[],
  labels: ScheduleLabels,
  color: string,
  pattern: "" | "/" = "",
): Data {
  return {
    base: items.map((item) => item.start),
    customdata: items.map((item) => [
      labels.orders[item.operation.orderId] ?? item.operation.orderId,
      item.operation.sequenceNo,
      item.run,
      labels.machines[item.operation.machineId] ?? item.operation.machineId,
      labels.workers[item.operation.workerId] ?? item.operation.workerId,
      item.start,
      item.end,
      item.changed ? "Changed" : "Preserved",
    ]),
    hovertemplate:
      "<b>%{customdata[0]} · Operation %{customdata[1]}</b><br>%{customdata[2]} · %{customdata[3]}<br>Worker %{customdata[4]}<br>Minute %{customdata[5]}–%{customdata[6]}<br><b>%{customdata[7]}</b><extra></extra>",
    marker: {
      color,
      line: { color: pattern ? "#7e2b1d" : "#233b35", width: pattern ? 2.4 : 0.8 },
      pattern: { shape: pattern, solidity: 0.25 },
    },
    name,
    orientation: "h",
    text: items.map(
      (item) =>
        `${labels.orders[item.operation.orderId] ?? item.operation.orderId} · ${item.operation.sequenceNo}`,
    ),
    textfont: { color: "#ffffff", size: 10 },
    textposition: "inside",
    type: "bar",
    x: items.map((item) => item.end - item.start),
    y: items.map((item) => rowLabel(item.run, item.operation, labels)),
  } as Data;
}

export function ScheduleComparisonTimeline({
  details,
  labels,
  reference,
  timezone,
}: {
  details: ScheduleDetail[];
  labels: ScheduleLabels;
  reference: ScheduleDetail;
  timezone: string;
}) {
  const candidates = details.filter((run) => run.id !== reference.id);
  const [comparedId, setComparedId] = useState(candidates[0]?.id ?? "");
  const [changedOnly, setChangedOnly] = useState(false);
  const chartRef = useRef<HTMLDivElement>(null);
  const captionId = useId();
  const compared = candidates.find((run) => run.id === comparedId) ?? candidates[0];

  const items = (() => {
    if (!compared) return [];
    const baseline = new Map(
      reference.operations.map((operation) => [operation.operationId, operation]),
    );
    const comparedOffset = runOffset(reference, compared);
    const changedIds = new Set(
      compared.operations
        .filter((operation) =>
          assignmentChanged(baseline.get(operation.operationId), operation, reference, compared),
        )
        .map((operation) => operation.operationId),
    );
    const referenceItems = reference.operations
      .filter((operation) => !changedOnly || changedIds.has(operation.operationId))
      .map((operation) => ({
        changed: changedIds.has(operation.operationId),
        end: operation.end,
        operation,
        run: "Reference" as const,
        start: operation.start,
      }));
    const comparedItems = compared.operations
      .filter((operation) => !changedOnly || changedIds.has(operation.operationId))
      .map((operation) => ({
        changed: changedIds.has(operation.operationId),
        end: operation.end + comparedOffset,
        operation,
        run: "Compared" as const,
        start: operation.start + comparedOffset,
      }));
    return [...referenceItems, ...comparedItems];
  })();

  const comparedItems = items.filter((item) => item.run === "Compared");
  const changedItems = comparedItems.filter((item) => item.changed);
  const machineChanges = changedItems.filter((item) => {
    const before = reference.operations.find(
      (operation) => operation.operationId === item.operation.operationId,
    );
    return !before || before.machineId !== item.operation.machineId;
  }).length;
  const workerChanges = changedItems.filter((item) => {
    const before = reference.operations.find(
      (operation) => operation.operationId === item.operation.operationId,
    );
    return !before || before.workerId !== item.operation.workerId;
  }).length;
  const isRecovery = compared?.sourceScheduleRunId === reference.id;
  const visibleSpan = items.length
    ? Math.max(...items.map((item) => item.end)) - Math.min(...items.map((item) => item.start))
    : 0;

  useEffect(() => {
    const node = chartRef.current;
    if (!node || !compared || !items.length) return;
    let active = true;
    void import("plotly.js-dist-min").then(async (module) => {
      if (!active) return;
      const Plotly = module.default;
      const referenceItems = items.filter((item) => item.run === "Reference");
      const preserved = comparedItems.filter((item) => !item.changed);
      const changed = comparedItems.filter((item) => item.changed);
      const traces: Data[] = [];
      if (referenceItems.length)
        traces.push(traceFor("Reference", referenceItems, labels, "#6d7773"));
      if (preserved.length)
        traces.push(traceFor("Compared · preserved", preserved, labels, "#176b58"));
      if (changed.length)
        traces.push(traceFor("Compared · changed", changed, labels, "#b6482c", "/"));
      const minimum = Math.min(...items.map((item) => item.start));
      const maximum = Math.max(...items.map((item) => item.end));
      const padding = Math.max(15, Math.round((maximum - minimum) * 0.025));
      const resourceRows = new Set(items.map((item) => rowLabel(item.run, item.operation, labels)));
      const layout: Partial<Layout> = {
        autosize: true,
        bargap: 0.3,
        barmode: "overlay",
        font: { color: "#13231f", family: "IBM Plex Sans, sans-serif", size: 11 },
        height: Math.max(440, resourceRows.size * 42 + 170),
        hoverlabel: { bgcolor: "#102a24", bordercolor: "#4f8e7e", font: { color: "#ffffff" } },
        legend: { orientation: "h", x: 0, y: 1.13 },
        margin: { b: 66, l: 220, r: 24, t: 76 },
        paper_bgcolor: "#fffdf8",
        plot_bgcolor: "#f4f2eb",
        xaxis: {
          gridcolor: "#d7dad1",
          range: [Math.max(0, minimum - padding), maximum + padding],
          title: { text: `Minute relative to reference plan · ${timezone}` },
          zeroline: false,
        },
        yaxis: { automargin: true, categoryorder: "category ascending", fixedrange: true },
      };
      const config: Partial<Config> = {
        displaylogo: false,
        modeBarButtonsToRemove: ["lasso2d", "select2d"],
        responsive: true,
        scrollZoom: true,
      };
      await Plotly.newPlot(node, traces, layout, config);
      if (!active) return;
      node.querySelectorAll<SVGPathElement>("g.trace.bars path").forEach((path) => {
        path.setAttribute("tabindex", "0");
        path.setAttribute("role", "img");
        path.setAttribute(
          "aria-label",
          "Schedule operation in the synchronized comparison. Exact values are available in the operation differences table.",
        );
      });
    });
    return () => {
      active = false;
      void import("plotly.js-dist-min").then((module) => module.default.purge(node));
    };
  }, [compared, comparedItems, items, labels, reference, timezone]);

  if (!compared) return null;
  return (
    <section
      className="panel comparison-timeline-panel"
      aria-labelledby="comparison-timeline-heading"
    >
      <div className="comparison-timeline-heading">
        <div>
          <p className="page-kicker">
            {isRecovery
              ? "Source vs repaired · shared time scale"
              : "Reference vs compared · shared time scale"}
          </p>
          <h2 id="comparison-timeline-heading">
            {isRecovery ? "Recovery change timeline" : "Assignment change timeline"}
          </h2>
          <p>
            Reference anchor {formatMinuteInTimezone(reference.planningStartAt, 0, timezone)} ·{" "}
            {timezone}
          </p>
        </div>
        <div className="comparison-timeline-controls">
          <label>
            Compared run
            <select value={compared.id} onChange={(event) => setComparedId(event.target.value)}>
              {candidates.map((run) => (
                <option key={run.id} value={run.id}>
                  {run.name}
                </option>
              ))}
            </select>
          </label>
          <label className="comparison-check">
            <input
              checked={changedOnly}
              onChange={(event) => setChangedOnly(event.target.checked)}
              type="checkbox"
            />
            Changed operations only
          </label>
        </div>
      </div>
      <dl className="comparison-change-summary" aria-label="Assignment change summary">
        <div>
          <dt>Changed operations</dt>
          <dd>{changedItems.length}</dd>
        </div>
        <div>
          <dt>Machine reassignments</dt>
          <dd>{machineChanges}</dd>
        </div>
        <div>
          <dt>Worker reassignments</dt>
          <dd>{workerChanges}</dd>
        </div>
        <div>
          <dt>Visible plan span</dt>
          <dd>{formatMinutes(visibleSpan)}</dd>
        </div>
      </dl>
      {items.length ? (
        <figure className="gantt-figure comparison-gantt-figure">
          <div
            aria-describedby={captionId}
            aria-label="Synchronized reference and compared schedule timeline"
            className="comparison-timeline-canvas"
            ref={chartRef}
            role="group"
          />
          <figcaption id={captionId}>
            Matching machine rows use one time scale. Hatched compared bars changed machine, worker,
            start, or end. The operation differences table is the exact text alternative.
          </figcaption>
        </figure>
      ) : (
        <EmptyState
          compact
          description="Clear “Changed operations only” to restore the complete reference and compared plans."
          title="No changed operations match this view."
        />
      )}
    </section>
  );
}
