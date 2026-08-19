import { describe, expect, it } from "vitest";

import {
  baselineScheduleResponseSchema,
  optimizedScheduleResponseSchema,
  rescheduleDataSchema,
  scheduleValidationResponseSchema,
  simulationResponseSchema,
} from "./schemas";

function scheduleMetricsFixture() {
  return {
    completedOrders: 1,
    delayCostPaise: 0,
    machineBusyMinutes: { "machine-1": 60 },
    machineCostPaise: 60_000,
    machineUtilizationBp: { "machine-1": 1250 },
    makespanMinutes: 60,
    maximumWorkerExposureIndex: 120,
    onTimeOrders: 1,
    onTimeRateBp: 10_000,
    orderCompletionMinutes: { "order-1": 60 },
    orderTardinessMinutes: { "order-1": 0 },
    overtimeLabourCostPaise: 0,
    regularLabourCostPaise: 30_000,
    totalEstimatedCostPaise: 90_000,
    totalExactOvertimeMinutes: 0,
    totalExposureExcess: 0,
    totalExposureIndex: 120,
    totalOvertimeProxyMinutes: 0,
    totalProcessingMinutes: 50,
    totalSetupMinutes: 10,
    totalTardinessMinutes: 0,
    weightedTardiness: 0,
    workerBusyMinutes: { "worker-1": 60 },
    workerExactOvertimeMinutes: { "worker-1": 0 },
    workerExposureExcess: { "worker-1": 0 },
    workerExposureIndex: { "worker-1": 120 },
    workerOvertimeProxyMinutes: { "worker-1": 0 },
    workerUtilizationBp: { "worker-1": 1250 },
    workloadCvBp: 0,
    workloadRangeBp: 0,
  };
}

function responseFixture() {
  return {
    data: {
      canonicalPreviewHash: "a".repeat(64),
      counts: { candidates: 1, machines: 1, operations: 1, orders: 1, workers: 1 },
      infeasibilityDiagnostics: [],
      limitUsage: {
        maximumCandidates: 1_500,
        maximumHorizonMinutes: 10_080,
        maximumMachines: 20,
        maximumOperations: 200,
        maximumOrders: 50,
        maximumWorkers: 50,
      },
      normalizedProblem: {
        machines: [],
        metadata: { horizonMinutes: 480, problemId: "problem-1", schemaVersion: "1.0" },
        orders: [],
        schemaVersion: "1.0",
        workers: [],
      },
      schemaVersion: "1.0",
      warnings: [],
    },
    meta: {
      apiVersion: "1.0",
      requestId: "d9a26a52-1297-4d56-9055-7831ff609b9b",
    },
  };
}

describe("schedule validation response boundary", () => {
  it("accepts the versioned bounded response", () => {
    expect(scheduleValidationResponseSchema.parse(responseFixture()).data.counts.candidates).toBe(
      1,
    );
  });

  it("rejects contract drift and unsafe counts", () => {
    const fixture = responseFixture();
    fixture.data.schemaVersion = "2.0";
    fixture.data.counts.candidates = 1_501;

    expect(scheduleValidationResponseSchema.safeParse(fixture).success).toBe(false);
  });
});

describe("rescheduling response boundary", () => {
  function recoveryFixture() {
    const assignment = {
      end: 150,
      machineId: "machine-1",
      operationId: "operation-1",
      processingMinutes: 50,
      setupMinutes: 10,
      start: 90,
      workerId: "worker-1",
    };
    return {
      changes: [
        {
          after: assignment,
          before: { ...assignment, end: 60, start: 0 },
          changed: true,
          explanation: "operation-1: start moved from minute 0 to 90.",
          machineChanged: false,
          operationId: "operation-1",
          reasonCodes: ["MATERIAL_NOT_READY"],
          startShiftMinutes: 90,
          workerChanged: false,
        },
      ],
      executionHistory: [],
      preview: {
        affectedOperationIds: ["operation-1"],
        classifications: [
          {
            affectedReasonCodes: ["MATERIAL_NOT_READY"],
            directlyAffected: true,
            operationId: "operation-1",
            state: "AFFECTED_PENDING",
          },
        ],
        directlyAffectedOperationIds: ["operation-1"],
        frozenOperationIds: [],
        movableOperationIds: ["operation-1"],
      },
      relaxationDiagnostics: [],
      repairMode: "LOCAL_REPAIR",
      schedule: {
        assignments: [assignment],
        objectiveProvenance: {
          coefficients: { scheduleInstability: 1 },
          effectiveWeights: { scheduleInstability: 100 },
          metricDefinitions: {
            scheduleInstability: { description: "Source schedule changes.", unit: "point" },
          },
          mode: "RECOVERY",
          precision: 1_000_000,
          rawComponents: { scheduleInstability: 90 },
          scales: { scheduleInstability: 1_000 },
          scaleSource: "SAME_SNAPSHOT_EDD_BASELINE",
          totalWeightedObjective: 90,
          weightedContributions: { scheduleInstability: 90 },
        },
        status: "FEASIBLE",
      },
      schemaVersion: "1.0",
      stability: {
        changedOperationCount: 1,
        exactOvertimeChangeMinutes: 0,
        futureMakespanMinutes: 150,
        machineChangeCount: 0,
        makespanChangeMinutes: 90,
        stabilityPenalty: 90,
        tardinessChangeMinutes: 0,
        totalStartShiftMinutes: 90,
        unaffectedChangeCount: 0,
        workerChangeCount: 0,
      },
    };
  }

  it("accepts classified changes with factual reasons", () => {
    expect(rescheduleDataSchema.safeParse(recoveryFixture()).success).toBe(true);
  });

  it("rejects an unexplained changed operation", () => {
    const fixture = recoveryFixture();
    const [change] = fixture.changes;
    if (!change) throw new Error("Recovery fixture must contain a change.");
    change.reasonCodes = [];
    change.explanation = "";

    expect(rescheduleDataSchema.safeParse(fixture).success).toBe(false);
  });
});

describe("baseline schedule response boundary", () => {
  function baselineFixture() {
    return {
      data: {
        algorithm: "EDD",
        assignments: [
          {
            end: 60,
            machineId: "machine-1",
            operationId: "operation-1",
            processingMinutes: 50,
            setupMinutes: 10,
            start: 0,
            workerId: "worker-1",
          },
        ],
        diagnostics: [],
        metrics: {
          completedOrders: 1,
          delayCostPaise: 0,
          machineBusyMinutes: { "machine-1": 60 },
          machineCostPaise: 60_000,
          machineUtilizationBp: { "machine-1": 1250 },
          makespanMinutes: 60,
          maximumWorkerExposureIndex: 120,
          onTimeOrders: 1,
          onTimeRateBp: 10_000,
          orderCompletionMinutes: { "order-1": 60 },
          orderTardinessMinutes: { "order-1": 0 },
          overtimeLabourCostPaise: 0,
          regularLabourCostPaise: 30_000,
          totalEstimatedCostPaise: 90_000,
          totalExactOvertimeMinutes: 0,
          totalExposureExcess: 0,
          totalExposureIndex: 120,
          totalOvertimeProxyMinutes: 0,
          totalProcessingMinutes: 50,
          totalSetupMinutes: 10,
          totalTardinessMinutes: 0,
          weightedTardiness: 0,
          workerBusyMinutes: { "worker-1": 60 },
          workerExactOvertimeMinutes: { "worker-1": 0 },
          workerExposureExcess: { "worker-1": 0 },
          workerExposureIndex: { "worker-1": 120 },
          workerOvertimeProxyMinutes: { "worker-1": 0 },
          workerUtilizationBp: { "worker-1": 1250 },
          workloadCvBp: 0,
          workloadRangeBp: 0,
        },
        objectiveProvenance: null,
        schemaVersion: "1.0",
        solver: null,
        status: "FEASIBLE",
        unscheduledOperationIds: [],
      },
      meta: {
        apiVersion: "1.0",
        requestId: "d9a26a52-1297-4d56-9055-7831ff609b9b",
      },
    };
  }

  it("accepts a feasible baseline with bounded metrics", () => {
    expect(baselineScheduleResponseSchema.safeParse(baselineFixture()).success).toBe(true);
  });

  it("rejects a fabricated optimal claim for a dispatching baseline", () => {
    const fixture = baselineFixture();
    fixture.data.status = "OPTIMAL";

    expect(baselineScheduleResponseSchema.safeParse(fixture).success).toBe(false);
  });

  it("requires bounded solver provenance for an optimized response", () => {
    const base = baselineFixture();
    const fixture = {
      ...base,
      data: {
        ...base.data,
        algorithm: "CP_SAT",
        status: "OPTIMAL",
        solver: {
          bestObjectiveBound: 15,
          branches: 1,
          candidateCount: 1,
          conflicts: 0,
          engine: "OR_TOOLS_CP_SAT",
          engineVersion: "9.15.6755",
          objectiveUpperBound: 10_000,
          objectiveValue: 15,
          operationCount: 1,
          randomSeed: 12345,
          rawStatus: "OPTIMAL",
          relativeGap: 0,
          searchWorkers: 2,
          timeLimitSeconds: 20,
          wallTimeSeconds: 0.01,
        },
        objectiveProvenance: {
          coefficients: { makespan: 250_000 },
          effectiveWeights: { makespan: 100 },
          metricDefinitions: {
            makespan: { description: "Maximum operation end offset.", unit: "minute" },
          },
          mode: "DELIVERY_FIRST",
          precision: 1_000_000,
          rawComponents: { makespan: 60 },
          scales: { makespan: 60 },
          scaleSource: "SAME_SNAPSHOT_EDD_BASELINE",
          totalWeightedObjective: 15_000_000,
          weightedContributions: { makespan: 15_000_000 },
        },
      },
    };

    expect(optimizedScheduleResponseSchema.safeParse(fixture).success).toBe(true);
  });
});

describe("simulation response boundary", () => {
  function simulationFixture() {
    const comparison = {
      absoluteDifference: 0,
      confidenceInterval95High: null,
      confidenceInterval95Low: null,
      percentageDifference: 0,
      plannedValue: 60,
      simulatedMean: 60,
    };
    return {
      data: {
        assumptions: ["Setup durations are deterministic."],
        baseSeed: 12_345,
        engine: "SIMPY",
        engineVersion: "4.1.2",
        executionPolicy: "FOLLOW_PLANNED_RESOURCE_ASSIGNMENT",
        plannedComparisons: { makespanMinutes: comparison },
        plannedMetrics: scheduleMetricsFixture(),
        replicationCount: 1,
        replications: [
          {
            breakdownSeed: 4,
            generatedDisruptions: [],
            metrics: scheduleMetricsFixture(),
            operations: [
              {
                actualEnd: 60,
                actualStart: 0,
                calendarDelayMinutes: 0,
                machineId: "machine-1",
                operationId: "operation-1",
                plannedEnd: 60,
                plannedStart: 0,
                resourceWaitMinutes: 0,
                reworkCount: 0,
                reworkMinutes: 0,
                sampledProcessingMinutes: 50,
                setupMinutes: 10,
                workerId: "worker-1",
              },
            ],
            processingSeed: 2,
            replication: 0,
            reworkSeed: 3,
            runtimeMilliseconds: 1,
            seed: 1,
          },
        ],
        scenarioName: "deterministic fixture",
        schemaVersion: "1.0",
        seedDerivation: "sha256(base seed, replication and stream name)",
        summaries: {
          makespanMinutes: {
            confidenceInterval95High: null,
            confidenceInterval95Low: null,
            count: 1,
            maximum: 60,
            mean: 60,
            median: 60,
            minimum: 60,
            standardDeviation: 0,
          },
        },
        warnings: [
          {
            code: "CONFIDENCE_INTERVAL_UNAVAILABLE",
            details: {},
            message: "At least two replications are required.",
          },
        ],
      },
      meta: {
        apiVersion: "1.0",
        requestId: "d9a26a52-1297-4d56-9055-7831ff609b9b",
      },
    };
  }

  it("accepts seeded simulation provenance and bounded replication details", () => {
    expect(simulationResponseSchema.safeParse(simulationFixture()).success).toBe(true);
  });

  it("rejects partial replication details and summary counts", () => {
    const fixture = simulationFixture();
    fixture.data.replicationCount = 2;

    expect(simulationResponseSchema.safeParse(fixture).success).toBe(false);
  });
});
