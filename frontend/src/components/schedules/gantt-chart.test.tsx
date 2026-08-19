import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ScheduleComparisonTimeline } from "./comparison-timeline";
import {
  buildOperationTraces,
  buildPlanningDays,
  buildTimelineAxis,
  GanttChart,
} from "./gantt-chart";
import {
  scheduleTimelineMarkers,
  type ScheduleDetail,
  type ScheduleLabels,
  type ScheduleMetrics,
  type ScheduleOperation,
} from "./schedule-model";

const plotly = vi.hoisted(() => ({
  hover: vi.fn(),
  newPlot: vi.fn(async (...args: [HTMLElement, unknown[], unknown?, unknown?]) => {
    const [node, traces] = args;
    const marks = Math.max(1, traces.length);
    node.innerHTML = `<svg>${Array.from(
      { length: marks },
      () => '<g class="trace bars"><path></path></g>',
    ).join("")}</svg>`;
    return node;
  }),
  purge: vi.fn(),
  resize: vi.fn(),
  unhover: vi.fn(),
}));

vi.mock("plotly.js-dist-min", () => ({
  default: {
    Fx: { hover: plotly.hover, unhover: plotly.unhover },
    newPlot: plotly.newPlot,
    Plots: { resize: plotly.resize },
    purge: plotly.purge,
  },
}));

const labels: ScheduleLabels = {
  machines: { "machine-1": "MILL-01 · Primary mill" },
  orders: { "order-1": "ORD-001", "order-2": "ORD-002" },
  workers: { "worker-1": "W-01 · Worker 1", "worker-2": "W-02 · Worker 2" },
};

const operations: ScheduleOperation[] = [
  {
    end: 90,
    machineChanged: false,
    machineId: "machine-1",
    operationId: "operation-1",
    orderId: "order-1",
    processingMinutes: 75,
    reasonCodes: [],
    riskScore: 2,
    sequenceNo: 1,
    setupMinutes: 15,
    start: 0,
    startShiftMinutes: null,
    workerChanged: false,
    workerId: "worker-1",
  },
  {
    end: 160,
    explanation: "Worker changed after the absence window.",
    machineChanged: false,
    machineId: "machine-1",
    operationId: "operation-2",
    orderId: "order-2",
    processingMinutes: 60,
    reasonCodes: ["WORKER_ABSENCE_AVOIDANCE"],
    riskScore: 4,
    sequenceNo: 1,
    setupMinutes: 10,
    start: 90,
    startShiftMinutes: 30,
    workerChanged: true,
    workerId: "worker-2",
  },
];

const metrics = {
  workerBusyMinutes: { "worker-1": 90, "worker-2": 70 },
  workerExactOvertimeMinutes: { "worker-1": 0, "worker-2": 20 },
  workerExposureExcess: { "worker-1": 0, "worker-2": 40 },
  workerExposureIndex: { "worker-1": 180, "worker-2": 280 },
  workerUtilizationBp: { "worker-1": 7500, "worker-2": 9100 },
} as unknown as ScheduleMetrics;

function detail(overrides: Partial<ScheduleDetail> = {}): ScheduleDetail {
  return {
    algorithm: "FULL_RESCHEDULE",
    completedAt: "2026-08-11T04:00:00Z",
    createdAt: "2026-08-11T03:00:00Z",
    diagnostics: {},
    horizonMinutes: 480,
    id: "run-repaired",
    inputHash: "hash",
    isPublished: false,
    metrics,
    name: "Repaired plan",
    objectiveMode: "RECOVERY",
    objectiveValue: 1,
    objectiveWeights: {},
    operations,
    parameters: {},
    planningStartAt: "2026-08-11T02:30:00Z",
    randomSeed: 42,
    searchWorkers: 1,
    solveTimeMs: 100,
    sourceScheduleRunId: "run-reference",
    status: "FEASIBLE",
    warnings: [],
    ...overrides,
  };
}

beforeEach(() => {
  Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
    configurable: true,
    value: vi.fn(() => null),
  });
  plotly.hover.mockReset();
  plotly.newPlot.mockClear();
  plotly.purge.mockReset();
  plotly.resize.mockReset();
  plotly.unhover.mockReset();
});

describe("production Gantt", () => {
  it("places processing after setup instead of colouring the whole reservation as processing", () => {
    const { points, traces } = buildOperationTraces(
      [operations[0]!],
      labels,
      "machine",
      "2026-08-11T02:30:00Z",
      "Asia/Kolkata",
    );
    const setupTrace = traces[0] as { base: number[]; name: string; x: number[] };
    const processingTrace = traces[1] as { base: number[]; name: string; x: number[] };

    expect(setupTrace).toMatchObject({ base: [0], name: "ORD-001 setup", x: [15] });
    expect(processingTrace).toMatchObject({ base: [15], name: "ORD-001", x: [75] });
    expect(points.map((point) => point.ariaLabel)).toEqual([
      expect.stringMatching(/setup starts 11 Aug, 08:00.*processing starts 11 Aug, 08:15/i),
      expect.stringMatching(/processing starts 11 Aug, 08:15.*ends 11 Aug, 09:30/i),
    ]);
  });

  it("renders real worker evidence and makes chart marks keyboard focusable", async () => {
    render(
      <GanttChart
        horizonMinutes={480}
        labels={labels}
        markers={[
          {
            end: 120,
            kind: "MACHINE_BREAKDOWN",
            resourceId: "machine-1",
            resourceType: "machine",
            start: 60,
          },
        ]}
        metrics={metrics}
        operations={operations}
        perspective="machine"
        planningStartAt="2026-08-11T02:30:00Z"
        timezone="Asia/Kolkata"
      />,
    );

    expect(screen.getByRole("heading", { name: "Machine production timeline" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Worker load" })).toBeVisible();
    expect(screen.getByText("91.0%")).toBeVisible();
    expect(screen.getByText("20m exact overtime")).toHaveClass("capacity-alert");
    expect(screen.getByText("Exposure 280 · 40 over limit")).toHaveClass("capacity-alert");
    expect(screen.getByText(/Utilization is calculated by the backend/)).toBeVisible();

    await waitFor(() => expect(plotly.newPlot).toHaveBeenCalledOnce());
    expect(plotly.newPlot.mock.calls[0]?.[2]).toEqual(
      expect.objectContaining({
        shapes: [expect.objectContaining({ type: "rect", x0: 60, x1: 120 })],
      }),
    );
    expect(screen.getByText(/hatched lead-in is setup/i)).toBeVisible();
    const operationMark = await screen.findByRole("img", {
      name: /ORD-001, operation 1 setup phase, MILL-01.*processing starts.*setup 15 minutes.*preserved assignment/i,
    });
    expect(operationMark).toHaveAttribute("tabindex", "0");
    fireEvent.focus(operationMark);
    expect(plotly.hover).toHaveBeenCalledOnce();
  });

  it("filters one machine without changing the persisted metric source", async () => {
    const user = userEvent.setup();
    render(
      <GanttChart
        horizonMinutes={480}
        labels={labels}
        metrics={metrics}
        operations={operations}
        perspective="machine"
        planningStartAt="2026-08-11T02:30:00Z"
        timezone="Asia/Kolkata"
      />,
    );
    await user.selectOptions(screen.getByLabelText("Filter machine"), "machine-1");
    expect(screen.getByText("2", { selector: ".gantt-summary dd" })).toBeVisible();
    expect(screen.getByText("91.0%")).toBeVisible();
  });

  it("switches from a planning-day overview to hourly ticks on the selected day", async () => {
    const user = userEvent.setup();
    const multiDayOperations = [
      operations[0]!,
      {
        ...operations[1]!,
        end: 1_600,
        start: 1_530,
      },
    ];
    render(
      <GanttChart
        horizonMinutes={2_880}
        labels={labels}
        markers={[
          {
            end: null,
            kind: "CURRENT_TIME",
            resourceId: null,
            resourceType: null,
            start: 1_440,
          },
        ]}
        operations={multiDayOperations}
        perspective="machine"
        planningStartAt="2026-08-11T02:30:00Z"
        timezone="Asia/Kolkata"
      />,
    );

    await waitFor(() => expect(plotly.newPlot).toHaveBeenCalledOnce());
    const overviewLayout = plotly.newPlot.mock.calls[0]?.[2] as {
      xaxis: { range: number[]; ticktext: string[]; title: { text: string } };
    };
    expect(overviewLayout.xaxis).toMatchObject({
      range: [0, 2_880],
      ticktext: ["Day 1<br>Tue 11 Aug", "Day 2<br>Wed 12 Aug"],
      title: { text: "Planning day \u00b7 Asia/Kolkata" },
    });
    expect(screen.getByRole("status")).toHaveTextContent("2 planning days");
    expect(screen.getByText("Persisted event")).toBeVisible();

    await user.selectOptions(screen.getByLabelText("Timeline scale"), "HOURS");
    expect(screen.queryByText("Persisted event")).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Planning day"), "1");
    const planningDays = buildPlanningDays(2_880, "2026-08-11T02:30:00Z", "Asia/Kolkata");
    const hourlyAxis = buildTimelineAxis({
      horizonMinutes: 2_880,
      planningDay: planningDays[1]!,
      planningDays,
      planningStartAt: "2026-08-11T02:30:00Z",
      scale: "HOURS",
      timezone: "Asia/Kolkata",
    });
    expect(hourlyAxis).toMatchObject({
      range: [1_440, 2_880],
      title: "Hour on Day 2 \u00b7 Asia/Kolkata",
    });
    expect(hourlyAxis.tickvals.slice(0, 3)).toEqual([1_440, 1_500, 1_560]);
    expect(hourlyAxis.ticktext.slice(0, 3)).toEqual(["08:00", "09:00", "10:00"]);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Day 2 \u00b7 Wed 12 Aug, shown hour by hour",
    );
    expect(screen.getByText("Persisted event")).toBeVisible();
    expect(screen.getByLabelText("Visible timeline summary").querySelector("dd")).toHaveTextContent(
      "1",
    );
  });

  it("sends all 200 bounded operations through Plotly without creating React bar components", async () => {
    const targetOperations = Array.from({ length: 200 }, (_, index) => {
      const source = operations[index % operations.length]!;
      const start = index * 12;
      return {
        ...source,
        end: start + source.setupMinutes + source.processingMinutes,
        machineId: `machine-${(index % 5) + 1}`,
        operationId: `operation-${index}`,
        orderId: `order-${(index % 20) + 1}`,
        start,
      };
    });
    render(
      <GanttChart
        horizonMinutes={2_500}
        labels={labels}
        operations={targetOperations}
        perspective="machine"
        planningStartAt="2026-08-11T02:30:00Z"
        timezone="Asia/Kolkata"
      />,
    );
    await waitFor(() => expect(plotly.newPlot).toHaveBeenCalledOnce());
    const traces = plotly.newPlot.mock.calls[0]?.[1] as Array<{ name: string; x: unknown[] }>;
    const setupTraces = traces.filter((trace) => trace.name.endsWith(" setup"));
    const processingTraces = traces.filter((trace) => !trace.name.endsWith(" setup"));
    expect(setupTraces.reduce((total, trace) => total + trace.x.length, 0)).toBe(200);
    expect(processingTraces.reduce((total, trace) => total + trace.x.length, 0)).toBe(200);
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("resizes the chart for the print layout when the browser is about to print", async () => {
    render(
      <GanttChart
        horizonMinutes={480}
        labels={labels}
        metrics={metrics}
        operations={operations}
        perspective="machine"
        planningStartAt="2026-08-11T02:30:00Z"
        timezone="Asia/Kolkata"
      />,
    );
    await waitFor(() => expect(plotly.newPlot).toHaveBeenCalledOnce());

    window.dispatchEvent(new Event("beforeprint"));

    await waitFor(() => expect(plotly.resize).toHaveBeenCalledOnce());
    expect(plotly.resize).toHaveBeenCalledWith(
      screen.getByRole("group", { name: "machine schedule Gantt chart" }),
    );
  });
});

describe("persisted recovery visualization", () => {
  it("parses only stored recovery points and disruptions", () => {
    const markers = scheduleTimelineMarkers(
      detail({
        parameters: {
          currentMinute: 45,
          disruptions: [
            {
              endMinute: 120,
              machineId: "machine-1",
              startMinute: 60,
              type: "MACHINE_BREAKDOWN",
            },
            { startMinute: "not-a-number", type: "WORKER_ABSENCE" },
          ],
        },
      }),
    );
    expect(markers).toEqual([
      {
        end: null,
        kind: "CURRENT_TIME",
        resourceId: null,
        resourceType: null,
        start: 45,
      },
      {
        end: 120,
        kind: "MACHINE_BREAKDOWN",
        resourceId: "machine-1",
        resourceType: "machine",
        start: 60,
      },
    ]);
  });

  it("labels a proven source-linked view as recovery and a generic comparison neutrally", async () => {
    const reference = detail({
      algorithm: "EDD",
      id: "run-reference",
      name: "Published source",
      sourceScheduleRunId: null,
    });
    const { rerender } = render(
      <ScheduleComparisonTimeline
        details={[reference, detail()]}
        labels={labels}
        reference={reference}
        timezone="Asia/Kolkata"
      />,
    );
    expect(screen.getByRole("heading", { name: "Recovery change timeline" })).toBeVisible();
    expect(screen.getByText("Source vs repaired · shared time scale")).toBeVisible();

    rerender(
      <ScheduleComparisonTimeline
        details={[reference, detail({ sourceScheduleRunId: null })]}
        labels={labels}
        reference={reference}
        timezone="Asia/Kolkata"
      />,
    );
    expect(screen.getByRole("heading", { name: "Assignment change timeline" })).toBeVisible();
    expect(screen.queryByText("Source vs repaired · shared time scale")).not.toBeInTheDocument();
  });
});
