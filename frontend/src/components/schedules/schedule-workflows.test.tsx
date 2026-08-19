import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ScheduleList } from "./schedule-list";
import { ScheduleDetailView } from "./schedule-detail";
import {
  buildScheduleLabels,
  comparisonStatements,
  operationDifferences,
  type ScheduleDetail,
  type ScheduleOperation,
  type ScheduleRun,
} from "./schedule-model";
import { ScheduleWizard } from "./schedule-wizard";
import { ApiError } from "@/lib/api/errors";

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn(), push: vi.fn(), refresh: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push, refresh: mocks.refresh }),
}));
vi.mock("@/lib/api/session-client", () => ({
  apiDownloadWithSession: vi.fn(),
  apiRequestWithSession: mocks.apiRequest,
}));
vi.mock("./gantt-chart", () => ({
  GanttChart: () => <div data-testid="plotly-gantt">Gantt chart</div>,
}));

function run(overrides: Partial<ScheduleRun>): ScheduleRun {
  return {
    algorithm: "EDD",
    completedAt: "2026-08-10T09:00:00Z",
    createdAt: "2026-08-10T08:00:00Z",
    horizonMinutes: 1440,
    id: crypto.randomUUID(),
    inputHash: "same-hash",
    isPublished: false,
    metrics: null,
    name: "Run",
    objectiveMode: "BALANCED",
    planningStartAt: "2026-08-10T08:00:00Z",
    solveTimeMs: 125,
    sourceScheduleRunId: null,
    status: "FEASIBLE",
    ...overrides,
  };
}

beforeEach(() => {
  mocks.apiRequest.mockReset();
  mocks.push.mockReset();
  mocks.refresh.mockReset();
});

describe("schedule planning workflows", () => {
  it("filters runs and enables comparison only after two selections", async () => {
    const user = userEvent.setup();
    render(
      <ScheduleList
        canDelete={false}
        canManage
        factoryId="factory-1"
        runs={[
          run({ id: "11111111-1111-4111-8111-111111111111", name: "Feasible EDD" }),
          run({
            algorithm: "CP_SAT",
            id: "22222222-2222-4222-8222-222222222222",
            name: "Timed optimiser",
            status: "TIME_LIMIT_NO_SOLUTION",
          }),
        ]}
      />,
    );

    expect(screen.getByTitle("Select two to five runs")).toHaveClass("button-disabled");
    await user.click(screen.getByLabelText("Select Feasible EDD"));
    await user.click(screen.getByLabelText("Select Timed optimiser"));
    expect(screen.getByRole("link", { name: "Compare 2" })).toHaveAttribute(
      "href",
      "/schedules/compare?ids=11111111-1111-4111-8111-111111111111,22222222-2222-4222-8222-222222222222",
    );

    await user.selectOptions(screen.getByLabelText("Status"), "TIME_LIMIT_NO_SOLUTION");
    expect(screen.queryByText("Feasible EDD")).not.toBeInTheDocument();
    expect(screen.getByText("Timed optimiser")).toBeVisible();
  });

  it("lets an admin confirm deletion of one selected schedule and updates the list", async () => {
    const user = userEvent.setup();
    const selectedRun = run({
      id: "11111111-1111-4111-8111-111111111111",
      isPublished: true,
      name: "Published production plan",
    });
    mocks.apiRequest.mockResolvedValueOnce(undefined);
    render(<ScheduleList canDelete canManage factoryId="factory-1" runs={[selectedRun]} />);

    const deleteButton = screen.getByRole("button", { name: "Delete selected" });
    expect(deleteButton).toBeDisabled();
    await user.click(screen.getByLabelText("Select Published production plan"));
    expect(deleteButton).toBeEnabled();
    await user.click(deleteButton);

    const dialog = screen.getByRole("alertdialog", { name: "Delete this schedule?" });
    expect(dialog).toHaveTextContent("Published production plan");
    expect(dialog).toHaveTextContent("unpublished");
    expect(dialog).toHaveTextContent("immutable solver results");
    expect(document.body).toHaveStyle({ overflow: "hidden" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus());
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(document.body).not.toHaveStyle({ overflow: "hidden" });
    expect(deleteButton).toHaveFocus();

    await user.click(deleteButton);
    await user.click(screen.getByRole("button", { name: "Delete schedule" }));
    await waitFor(() =>
      expect(mocks.apiRequest).toHaveBeenCalledWith(
        "factories/factory-1/schedules/11111111-1111-4111-8111-111111111111",
        { method: "DELETE" },
      ),
    );
    expect(screen.queryByText("Published production plan")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("deleted from active views");
    expect(mocks.refresh).toHaveBeenCalledOnce();
  });

  it("does not expose schedule deletion to non-admin users", () => {
    render(
      <ScheduleList
        canDelete={false}
        canManage
        factoryId="factory-1"
        runs={[run({ name: "Planner plan" })]}
      />,
    );

    expect(screen.queryByRole("button", { name: "Delete selected" })).not.toBeInTheDocument();
  });

  it("keeps the selected row and explains a rejected deletion", async () => {
    const user = userEvent.setup();
    mocks.apiRequest.mockRejectedValueOnce(
      new ApiError("SCHEDULE_ACTIVE", "Still running.", 409, "request-delete"),
    );
    render(
      <ScheduleList
        canDelete
        canManage
        factoryId="factory-1"
        runs={[run({ name: "Solving production plan" })]}
      />,
    );

    await user.click(screen.getByLabelText("Select Solving production plan"));
    await user.click(screen.getByRole("button", { name: "Delete selected" }));
    await user.click(screen.getByRole("button", { name: "Delete schedule" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("cannot be deleted while validation or solving is in progress");
    expect(alert).toHaveTextContent("Request ID: request-delete");
    expect(screen.getByText("Solving production plan")).toBeVisible();
  });

  it("uses backend validation as the gate and sends the exact current payload", async () => {
    const user = userEvent.setup();
    mocks.apiRequest.mockResolvedValueOnce({
      data: {
        candidateCount: 4,
        canonicalPreviewHash: "abc123",
        normalizedRequest: {},
        operationCount: 2,
        warnings: [],
      },
    });
    render(
      <ScheduleWizard
        factoryId="factory-1"
        orderLabels={{ "11111111-1111-4111-8111-111111111111": "ORD-1" }}
        orders={[
          {
            code: "ORD-1",
            dueAt: "2026-08-12T08:00:00Z",
            id: "11111111-1111-4111-8111-111111111111",
            priority: 2,
            quantity: 5,
          },
        ]}
      />,
    );

    await user.click(screen.getByRole("button", { name: /Continue/ }));
    await user.click(screen.getByRole("button", { name: /Continue/ }));
    await user.click(screen.getByRole("button", { name: /Continue/ }));
    await user.click(screen.getByRole("button", { name: /Validate snapshot/ }));

    expect(await screen.findByText("Validation passed")).toBeVisible();
    expect(screen.getByText(/2 operations · 4 eligible/)).toBeVisible();
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "factories/factory-1/schedules/validate",
      expect.objectContaining({
        body: expect.objectContaining({
          algorithm: "HUMAN_CENTRIC_OPTIMIZED",
          orderIds: ["11111111-1111-4111-8111-111111111111"],
          objective: expect.objectContaining({ mode: "BALANCED" }),
        }),
        method: "POST",
      }),
    );
    expect(screen.getByRole("button", { name: /Review run/ })).toBeEnabled();
  });

  it("keeps a blocked validation diagnostic and the selected scope available", async () => {
    const user = userEvent.setup();
    mocks.apiRequest.mockRejectedValueOnce(
      new ApiError("SCHEDULE_INPUT_INVALID", "Invalid scope", 422, "request-1", {
        diagnostics: [
          {
            code: "NO_FEASIBLE_MACHINE_WORKER_PAIR",
            message: "Order 11111111-1111-4111-8111-111111111111 has no eligible pair.",
          },
        ],
      }),
    );
    render(
      <ScheduleWizard
        factoryId="factory-1"
        orderLabels={{ "11111111-1111-4111-8111-111111111111": "ORD-1" }}
        orders={[
          {
            code: "ORD-1",
            dueAt: "2026-08-12T08:00:00Z",
            id: "11111111-1111-4111-8111-111111111111",
            priority: 2,
            quantity: 5,
          },
        ]}
      />,
    );
    for (let index = 0; index < 3; index += 1) {
      await user.click(screen.getByRole("button", { name: /Continue/ }));
    }
    await user.click(screen.getByRole("button", { name: /Validate snapshot/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("NO FEASIBLE MACHINE WORKER PAIR");
    expect(screen.getByRole("alert")).toHaveTextContent("Order ORD-1 has no eligible pair");
    expect(screen.getByRole("alert")).not.toHaveTextContent("11111111-1111");
    expect(screen.queryByRole("button", { name: /Review run/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Back/ }));
    expect(screen.getByLabelText("Search workers")).toHaveValue(2);
  });
});

describe("schedule evidence models", () => {
  it("renders the accessible table for the 200-operation UI limit", async () => {
    const user = userEvent.setup();
    const operations: ScheduleOperation[] = Array.from({ length: 200 }, (_, index) => ({
      end: index * 10 + 8,
      machineChanged: false,
      machineId: `machine-${index % 5}`,
      operationId: `operation-${index.toString().padStart(3, "0")}`,
      orderId: `order-${index % 20}`,
      processingMinutes: 8,
      reasonCodes: [],
      riskScore: index % 10,
      sequenceNo: index + 1,
      setupMinutes: 0,
      start: index * 10,
      workerChanged: false,
      workerId: `worker-${index % 8}`,
    }));
    const detail = {
      algorithm: "EDD",
      bestBound: null,
      completedAt: "2026-08-10T09:00:00Z",
      createdAt: "2026-08-10T08:00:00Z",
      diagnostics: {},
      horizonMinutes: 3000,
      id: "11111111-1111-4111-8111-111111111111",
      inputHash: "hash",
      isPublished: false,
      metrics: null,
      name: "Two hundred operations",
      objectiveMode: "BALANCED",
      objectiveValue: null,
      objectiveWeights: {},
      operations,
      parameters: {},
      planningStartAt: "2026-08-10T08:00:00Z",
      randomSeed: 1,
      searchWorkers: 1,
      solveTimeMs: 10,
      sourceScheduleRunId: null,
      status: "FEASIBLE",
      warnings: [],
    } as ScheduleDetail;
    render(
      <ScheduleDetailView
        canManage={false}
        detail={detail}
        factoryId="factory-1"
        labels={{ machines: {}, orders: {}, workers: {} }}
        timezone="Asia/Kolkata"
      />,
    );
    expect(screen.getByTestId("plotly-gantt")).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "Operations" }));
    expect(screen.getByRole("table")).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Setup starts" })).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Processing starts" })).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Ends" })).toBeVisible();
    expect(screen.getAllByRole("row")).toHaveLength(201);
  });

  it("replaces an empty operations table with guidance to the warnings tab", async () => {
    const user = userEvent.setup();
    const detail = {
      algorithm: "CP_SAT",
      bestBound: null,
      completedAt: "2026-08-10T09:00:00Z",
      createdAt: "2026-08-10T08:00:00Z",
      diagnostics: {},
      horizonMinutes: 1440,
      id: "11111111-1111-4111-8111-111111111111",
      inputHash: "hash",
      isPublished: false,
      metrics: null,
      name: "Infeasible plan",
      objectiveMode: "BALANCED",
      objectiveValue: null,
      objectiveWeights: {},
      operations: [],
      parameters: {},
      planningStartAt: "2026-08-10T08:00:00Z",
      randomSeed: 1,
      searchWorkers: 1,
      solveTimeMs: 10,
      sourceScheduleRunId: null,
      status: "INFEASIBLE",
      warnings: [{ code: "NO_FEASIBLE_PAIR", message: "No eligible pair." }],
    } as ScheduleDetail;
    render(
      <ScheduleDetailView
        canManage
        detail={detail}
        factoryId="factory-1"
        labels={{ machines: {}, orders: {}, workers: {} }}
        timezone="Asia/Kolkata"
      />,
    );

    await user.click(screen.getByRole("tab", { name: "Operations" }));
    expect(screen.getByText("No scheduled operations.")).toBeVisible();
    expect(screen.queryByText("0 operations")).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Review warnings" }));
    expect(screen.getByRole("tab", { name: "Warnings" })).toHaveAttribute("aria-selected", "true");
  });

  it("handles 200 persisted operations and sorts differences deterministically", () => {
    const operations: ScheduleOperation[] = Array.from({ length: 200 }, (_, index) => ({
      end: index * 10 + 8,
      machineChanged: false,
      machineId: `machine-${index % 5}`,
      operationId: `operation-${index.toString().padStart(3, "0")}`,
      orderId: `order-${index % 20}`,
      processingMinutes: 8,
      reasonCodes: [],
      riskScore: index % 10,
      sequenceNo: index + 1,
      setupMinutes: 0,
      start: index * 10,
      workerChanged: false,
      workerId: `worker-${index % 8}`,
    }));
    const detail = { id: "reference", operations } as ScheduleDetail;
    const shifted = {
      id: "shifted",
      operations: operations.map((operation) => ({ ...operation, start: operation.start + 1 })),
    } as ScheduleDetail;

    const result = operationDifferences(detail, [shifted]);
    expect(result).toHaveLength(200);
    expect(result[0]).toMatchObject({
      after: { start: 1 },
      before: { start: 0 },
      change: "start +1m",
      operationId: "operation-000",
      runId: "shifted",
    });
  });

  it("builds consistent business-code labels without app-context coupling", () => {
    expect(
      buildScheduleLabels({
        machines: [{ code: "MC-01", id: "machine-1", name: "Laser" }],
        orders: [{ code: "ORD-1", id: "order-1", name: "Order one" }],
        workers: [{ code: "WK-01", id: "worker-1", name: "Asha" }],
      }),
    ).toEqual({
      machines: { "machine-1": "MC-01 · Laser" },
      orders: { "order-1": "ORD-1" },
      workers: { "worker-1": "WK-01 · Asha" },
    });
  });

  it("reports measured extrema without declaring a universally better run", () => {
    const metricValues = {
      makespanMinutes: 60,
      onTimeRateBp: 10000,
      totalExactOvertimeMinutes: 0,
      totalEstimatedCostPaise: 50000,
    };
    const statements = comparisonStatements([
      run({ metrics: metricValues as ScheduleRun["metrics"], name: "A" }),
      run({ metrics: metricValues as ScheduleRun["metrics"], name: "B" }),
    ]);
    expect(statements).toHaveLength(4);
    expect(statements.join(" ")).toContain("A, B");
    expect(statements.join(" ").toLowerCase()).not.toContain("better");
  });
});
