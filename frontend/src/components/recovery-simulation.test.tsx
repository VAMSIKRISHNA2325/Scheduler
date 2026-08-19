import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RecoveryConsole } from "./recovery/recovery-console";
import { buildObservedDays, minuteFromFactoryDateTime } from "./recovery/recovery-time";
import type {
  ScheduleDetail,
  ScheduleExecution,
  ScheduleOperation,
  ScheduleRun,
} from "./schedules/schedule-model";
import { SimulationWorkspace } from "./simulation/simulation-workspace";
import type { components } from "@/lib/api/generated/schema";

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn(), clipboard: vi.fn() }));

vi.mock("@/lib/api/session-client", () => ({ apiRequestWithSession: mocks.apiRequest }));
vi.mock("./simulation/planned-simulation-chart", () => ({
  PlannedSimulationChart: () => <div data-testid="simulation-chart">Simulation chart</div>,
}));

const operations: ScheduleOperation[] = [
  {
    end: 10,
    machineChanged: false,
    machineId: "machine-1",
    operationId: "operation-complete",
    orderId: "order-1",
    processingMinutes: 10,
    reasonCodes: [],
    riskScore: 1,
    sequenceNo: 1,
    setupMinutes: 0,
    start: 0,
    workerChanged: false,
    workerId: "worker-1",
  },
  {
    end: 30,
    machineChanged: false,
    machineId: "machine-1",
    operationId: "operation-current",
    orderId: "order-1",
    processingMinutes: 20,
    reasonCodes: [],
    riskScore: 2,
    sequenceNo: 2,
    setupMinutes: 0,
    start: 10,
    workerChanged: false,
    workerId: "worker-1",
  },
  {
    end: 55,
    machineChanged: false,
    machineId: "machine-2",
    operationId: "operation-pending",
    orderId: "order-2",
    processingMinutes: 25,
    reasonCodes: [],
    riskScore: 3,
    sequenceNo: 1,
    setupMinutes: 0,
    start: 30,
    workerChanged: false,
    workerId: "worker-2",
  },
];

function scheduleDetail(overrides: Partial<ScheduleDetail> = {}): ScheduleDetail {
  return {
    algorithm: "EDD",
    bestBound: null,
    completedAt: "2026-08-10T09:00:00Z",
    createdAt: "2026-08-10T08:00:00Z",
    diagnostics: {},
    horizonMinutes: 480,
    id: "11111111-1111-4111-8111-111111111111",
    inputHash: "source-hash",
    isPublished: true,
    metrics: {
      makespanMinutes: 55,
      onTimeRateBp: 10000,
      totalEstimatedCostPaise: 5000,
      totalExactOvertimeMinutes: 0,
      totalTardinessMinutes: 0,
    },
    name: "Accepted plan",
    objectiveMode: "BALANCED",
    objectiveValue: 55,
    objectiveWeights: {},
    operations,
    parameters: {},
    planningStartAt: "2026-08-10T08:00:00Z",
    randomSeed: 42,
    searchWorkers: 1,
    solveTimeMs: 10,
    sourceScheduleRunId: null,
    status: "FEASIBLE",
    warnings: [],
    ...overrides,
  } as ScheduleDetail;
}

const labels = {
  machines: { "machine-1": "Laser 1", "machine-2": "Press 2" },
  orders: { "order-1": "ORD-1", "order-2": "ORD-2", "order-3": "URG-3" },
  workers: { "worker-1": "Asha", "worker-2": "Bala" },
};

function renderRecovery(detail = scheduleDetail()) {
  render(
    <RecoveryConsole
      canManage
      detail={detail}
      factoryId="factory-1"
      labels={labels}
      machines={[
        { id: "machine-1", label: "Laser 1" },
        { id: "machine-2", label: "Press 2" },
      ]}
      orders={[
        { code: "ORD-1", id: "order-1", materialReadyMinute: 0, priority: 3, released: true },
        { code: "ORD-2", id: "order-2", materialReadyMinute: 20, priority: 3, released: true },
        { code: "URG-3", id: "order-3", materialReadyMinute: 0, priority: 5, released: true },
      ]}
      timezone="Asia/Kolkata"
      workers={[
        { id: "worker-1", label: "Asha" },
        { id: "worker-2", label: "Bala" },
      ]}
    />,
  );
}

function execution(id: string, name: string): ScheduleExecution {
  return {
    reusedIdempotencyKey: false,
    run: scheduleDetail({ id, name, sourceScheduleRunId: "11111111-1111-4111-8111-111111111111" }),
    solverStatus: "FEASIBLE",
  };
}

beforeEach(() => {
  mocks.apiRequest.mockReset();
  mocks.clipboard.mockReset();
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: mocks.clipboard.mockResolvedValue(undefined) },
  });
});

describe("disruption recovery console", () => {
  it("converts factory-local day, date and time into the canonical planning minute", async () => {
    const user = userEvent.setup();
    renderRecovery(scheduleDetail({ horizonMinutes: 2_880 }));

    expect(screen.queryByLabelText("Current minute")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Observed planning day")).toHaveValue("2026-08-10");
    expect(screen.getByLabelText("Observed date")).toHaveValue("2026-08-10");
    expect(screen.getByLabelText("Observed time")).toHaveValue("13:30");
    expect(screen.getByLabelText("Derived observed time")).toHaveTextContent("Minute 0 of 2880");

    await user.selectOptions(screen.getByLabelText("Observed planning day"), "2026-08-11");
    expect(screen.getByLabelText("Observed date")).toHaveValue("2026-08-11");
    expect(screen.getByLabelText("Observed time")).toHaveValue("13:30");
    expect(screen.getByLabelText("Derived observed time")).toHaveTextContent("Minute 1440 of 2880");

    fireEvent.change(screen.getByLabelText("Observed date"), {
      target: { value: "2026-08-12" },
    });
    expect(screen.getByLabelText("Observed planning day")).toHaveValue("2026-08-12");
    expect(screen.getByLabelText("Derived observed time")).toHaveTextContent("Minute 2880 of 2880");
  });

  it("blocks a local time outside the source planning horizon", () => {
    renderRecovery();

    fireEvent.change(screen.getByLabelText("Observed time"), { target: { value: "13:00" } });
    expect(screen.getByRole("alert")).toHaveTextContent("before this schedule's planning start");
    expect(screen.getByRole("button", { name: /Add events/ })).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Observed time"), { target: { value: "21:31" } });
    expect(screen.getByRole("alert")).toHaveTextContent("after this schedule's planning horizon");
    expect(screen.getByRole("button", { name: /Add events/ })).toBeDisabled();
  });

  it("uses neutral empty guidance when no operation crosses the observed time", () => {
    renderRecovery();
    fireEvent.change(screen.getByLabelText("Observed time"), { target: { value: "14:30" } });

    expect(screen.getByText("No operation crosses this exact time.")).toBeVisible();
    expect(screen.getByText("No operation crosses this exact time.").parentElement).toHaveClass(
      "empty-table",
    );
    expect(screen.getByText("No operation crosses this exact time.").parentElement).not.toHaveClass(
      "form-status",
    );
  });

  it("requires an explicit in-progress policy and exposes every required disruption form", async () => {
    const user = userEvent.setup();
    renderRecovery();
    fireEvent.change(screen.getByLabelText("Observed time"), { target: { value: "13:45" } });
    expect(screen.getByText(/ORD-1.*operation 2.*Laser 1.*Asha/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Add events/ }));

    expect(screen.getByText(/At least one is in progress/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Add disruption" }));
    expect(screen.getByRole("alert")).toHaveTextContent("resume-remaining or restart-full");
    await user.selectOptions(
      screen.getByLabelText("Interruption policy"),
      "RESUME_REMAINING_AFTER_RECOVERY",
    );
    await user.click(screen.getByRole("button", { name: "Add disruption" }));
    expect(screen.getByText("MACHINE BREAKDOWN")).toBeVisible();

    await user.click(screen.getByLabelText("Worker absence"));
    expect(screen.getByLabelText("Absent worker")).toBeVisible();
    await user.click(screen.getByLabelText("Material delay"));
    expect(screen.getByLabelText("Delayed order")).toBeVisible();
    expect(screen.getByLabelText("New material-ready minute")).toHaveValue(60);
    await user.selectOptions(screen.getByLabelText("Delayed order"), "order-2");
    expect(screen.getByLabelText("New material-ready minute")).toHaveValue(80);
    await user.click(screen.getByLabelText("Urgent order"));
    expect(screen.getByLabelText("Urgent released order")).toHaveValue("order-3");
  });

  it("shows directly affected evidence and persists separate local/full comparison runs", async () => {
    const user = userEvent.setup();
    const preview = {
      preview: {
        affectedOperationIds: ["operation-current", "operation-pending"],
        classifications: [
          {
            affectedReasonCodes: [],
            directlyAffected: false,
            operationId: "operation-complete",
            state: "COMPLETED",
          },
          {
            affectedReasonCodes: ["RESOURCE_DISRUPTION_INTERSECTION"],
            directlyAffected: true,
            operationId: "operation-current",
            state: "IN_PROGRESS",
          },
          {
            affectedReasonCodes: ["PRECEDENCE_PROPAGATION"],
            directlyAffected: false,
            operationId: "operation-pending",
            state: "PENDING_AFFECTED",
          },
        ],
        directlyAffectedOperationIds: ["operation-current"],
        frozenOperationIds: ["operation-complete"],
        movableOperationIds: ["operation-current", "operation-pending"],
      },
      sourceScheduleRunId: "11111111-1111-4111-8111-111111111111",
    };
    mocks.apiRequest.mockResolvedValueOnce({ data: preview }).mockResolvedValueOnce({
      data: {
        comparisonCoefficients: { makespan: 1 },
        full: execution("33333333-3333-4333-8333-333333333333", "Recovery / full"),
        fullComparableObjective: 100,
        local: execution("22222222-2222-4222-8222-222222222222", "Recovery / local"),
        localComparableObjective: 105,
        recommendationReason: "Local is feasible and within the configured tolerance.",
        recommendedMode: "LOCAL_REPAIR",
        toleranceBp: 1000,
      },
    });
    renderRecovery();
    fireEvent.change(screen.getByLabelText("Observed time"), { target: { value: "13:45" } });
    await user.click(screen.getByRole("button", { name: /Add events/ }));
    await user.selectOptions(
      screen.getByLabelText("Interruption policy"),
      "RESTART_FULL_OPERATION_AFTER_RECOVERY",
    );
    await user.click(screen.getByRole("button", { name: "Add disruption" }));
    await user.click(screen.getByRole("button", { name: /Preview impact/ }));

    expect(await screen.findByText("RESOURCE DISRUPTION INTERSECTION")).toBeVisible();
    expect(screen.getByText("Directly affected").previousSibling).toHaveTextContent("1");
    await user.click(screen.getByRole("button", { name: /Choose strategy/ }));
    expect(screen.getByText(/Visible recommendation rule/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Run recovery/ }));

    expect(await screen.findByText("LOCAL REPAIR")).toBeVisible();
    expect(screen.getByText("Recovery / local")).toBeVisible();
    expect(screen.getByText("Recovery / full")).toBeVisible();
    expect(screen.getAllByText("1 completed operations remained unchanged.")).toHaveLength(2);
    expect(mocks.apiRequest).toHaveBeenLastCalledWith(
      "factories/factory-1/schedules/11111111-1111-4111-8111-111111111111/reschedule/compare-strategies",
      expect.objectContaining({
        body: expect.objectContaining({
          currentMinute: 15,
          recovery: expect.objectContaining({ comparisonToleranceBp: 1000 }),
        }),
        method: "POST",
      }),
    );
  });
});

describe("factory-local recovery time conversion", () => {
  it("uses the factory timezone rather than the browser timezone", () => {
    expect(
      minuteFromFactoryDateTime("2026-08-10T08:00:00Z", "2026-08-10", "13:45", "Asia/Kolkata"),
    ).toBe(15);
    expect(buildObservedDays("2026-08-10T08:00:00Z", 2_880, "Asia/Kolkata")).toEqual([
      { date: "2026-08-10", label: "Monday, 10 Aug 2026" },
      { date: "2026-08-11", label: "Tuesday, 11 Aug 2026" },
      { date: "2026-08-12", label: "Wednesday, 12 Aug 2026" },
    ]);
  });

  it("refuses an ambiguous daylight-saving fallback minute", () => {
    expect(
      minuteFromFactoryDateTime("2026-11-01T04:00:00Z", "2026-11-01", "01:30", "America/New_York"),
    ).toBeNull();
  });
});

describe("bounded simulation workspace", () => {
  it("sends configured assumptions and exposes confidence intervals and reusable seed provenance", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: mocks.clipboard.mockResolvedValue(undefined) },
    });
    const metrics = {
      makespanMinutes: 55,
      onTimeRateBp: 10000,
      totalEstimatedCostPaise: 5000,
      totalExactOvertimeMinutes: 0,
      totalTardinessMinutes: 0,
    };
    const result = {
      baseSeed: 9876,
      completedAt: "2026-08-10T09:00:00Z",
      factoryId: "factory-1",
      id: "simulation-1",
      replications: 2,
      result: {
        assumptions: ["Processing durations use the selected deterministic distribution."],
        baseSeed: 9876,
        engine: "SIMPY",
        engineVersion: "4.1.1",
        executionPolicy: "FOLLOW_PLANNED_RESOURCE_ASSIGNMENT",
        plannedComparisons: {
          makespanMinutes: {
            absoluteDifference: 5,
            confidenceInterval95High: 65,
            confidenceInterval95Low: 55,
            percentageDifference: 9.1,
            plannedValue: 55,
            simulatedMean: 60,
          },
        },
        plannedMetrics: metrics,
        replicationCount: 2,
        replications: [
          {
            breakdownSeed: 13,
            generatedDisruptions: [],
            metrics,
            operations: [],
            processingSeed: 12,
            replication: 0,
            reworkSeed: 14,
            runtimeMilliseconds: 2,
            seed: 11,
          },
        ],
        scenarioName: "Deterministic proof",
        schemaVersion: "1.0",
        seedDerivation: "SHA-256 deterministic substreams",
        summaries: {
          makespanMinutes: {
            confidenceInterval95High: 65,
            confidenceInterval95Low: 55,
            count: 2,
            maximum: 65,
            mean: 60,
            median: 60,
            minimum: 55,
            standardDeviation: 7.1,
          },
        },
        warnings: [],
      },
      reusedIdempotencyKey: false,
      scenarioName: "Deterministic proof",
      scheduleRunId: "11111111-1111-4111-8111-111111111111",
      startedAt: "2026-08-10T08:59:00Z",
      status: "COMPLETE",
    } as unknown as components["schemas"]["PersistedSimulation"];
    mocks.apiRequest.mockResolvedValueOnce({ data: result });
    render(
      <SimulationWorkspace
        canManage
        factoryId="factory-1"
        machines={[{ id: "machine-1", label: "Laser 1" }]}
        runs={[
          {
            algorithm: "EDD",
            id: "11111111-1111-4111-8111-111111111111",
            name: "Accepted plan",
            status: "FEASIBLE",
          } as ScheduleRun,
        ]}
      />,
    );
    await user.selectOptions(screen.getByLabelText("Processing distribution"), "DETERMINISTIC");
    fireEvent.change(screen.getByLabelText("Replications"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Base seed"), { target: { value: "9876" } });
    await user.click(screen.getByRole("button", { name: "Run simulation" }));

    expect(await screen.findByTestId("simulation-chart")).toBeVisible();
    expect(screen.getByText("55m to 1h 05m")).toBeVisible();
    expect(screen.getByText("SHA-256 deterministic substreams")).toBeVisible();
    expect(screen.getByText("Assumptions and warnings")).toBeVisible();
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "factories/factory-1/schedules/11111111-1111-4111-8111-111111111111/simulations",
      expect.objectContaining({
        body: expect.objectContaining({
          configuration: expect.objectContaining({
            baseSeed: 9876,
            processingDistribution: "DETERMINISTIC",
            replications: 2,
          }),
          includeReplicationDetails: true,
        }),
        method: "POST",
      }),
    );
    await user.click(screen.getByRole("button", { name: "Copy and reuse seed" }));
    expect(mocks.clipboard).toHaveBeenCalledWith("9876");
    expect(screen.getByLabelText("Base seed")).toHaveValue(9876);
  });

  it("shows a disabled placeholder and explanatory help text when no run is feasible or optimal", () => {
    render(
      <SimulationWorkspace
        canManage
        factoryId="factory-1"
        machines={[{ id: "machine-1", label: "Laser 1" }]}
        runs={[
          {
            algorithm: "EDD",
            id: "run-infeasible",
            name: "Rejected plan",
            status: "INFEASIBLE",
          } as ScheduleRun,
        ]}
      />,
    );
    const select = screen.getByLabelText("Simulation schedule");
    expect(select).toBeDisabled();
    expect(screen.getByText("No feasible or optimal schedule yet")).toBeVisible();
    expect(
      screen.getByText(
        /Run a baseline or CP-SAT schedule that reaches FEASIBLE or OPTIMAL first\./,
      ),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Run simulation" })).toBeDisabled();
    expect(screen.getByText("No simulation result yet.")).toBeVisible();
  });
});
