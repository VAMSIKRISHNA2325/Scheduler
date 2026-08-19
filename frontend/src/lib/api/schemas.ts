import { z } from "zod";

const diagnosticSchema = z.strictObject({
  code: z.string().min(1),
  details: z.record(z.string(), z.unknown()),
  message: z.string().min(1),
  path: z.array(z.union([z.string(), z.number().int()])),
  severity: z.enum(["ERROR", "WARNING"]),
});

const responseMetaSchema = z.strictObject({
  apiVersion: z.literal("1.0"),
  appVersion: z.string().nullable().optional(),
  requestId: z.uuid(),
});

const schedulingProblemBoundarySchema = z.looseObject({
  machines: z.array(z.unknown()),
  metadata: z.looseObject({
    horizonMinutes: z.number().int().positive().max(10_080),
    problemId: z.string().min(1),
    schemaVersion: z.literal("1.0"),
  }),
  orders: z.array(z.unknown()),
  schemaVersion: z.literal("1.0"),
  workers: z.array(z.unknown()),
});

export const scheduleValidationResponseSchema = z.strictObject({
  data: z.strictObject({
    canonicalPreviewHash: z.string().regex(/^[a-f0-9]{64}$/),
    counts: z.strictObject({
      candidates: z.number().int().nonnegative().max(1_500),
      machines: z.number().int().nonnegative().max(20),
      operations: z.number().int().nonnegative().max(200),
      orders: z.number().int().nonnegative().max(50),
      workers: z.number().int().nonnegative().max(50),
    }),
    infeasibilityDiagnostics: z.array(diagnosticSchema),
    limitUsage: z.strictObject({
      maximumCandidates: z.literal(1_500),
      maximumHorizonMinutes: z.literal(10_080),
      maximumMachines: z.literal(20),
      maximumOperations: z.literal(200),
      maximumOrders: z.literal(50),
      maximumWorkers: z.literal(50),
    }),
    normalizedProblem: schedulingProblemBoundarySchema,
    schemaVersion: z.literal("1.0"),
    warnings: z.array(diagnosticSchema),
  }),
  meta: responseMetaSchema,
});

export type ScheduleValidationResponse = z.infer<typeof scheduleValidationResponseSchema>;

const nonnegativeMinuteMap = z.record(z.string().min(1), z.number().int().nonnegative());
const utilizationMap = z.record(z.string().min(1), z.number().int().nonnegative().max(10_000));
const baselineAlgorithms = new Set(["FCFS", "SPT", "EDD", "CRITICAL_RATIO"]);
const solverMetadataSchema = z.strictObject({
  bestObjectiveBound: z.number().nullable(),
  branches: z.number().int().nonnegative(),
  candidateCount: z.number().int().nonnegative().max(1_500),
  conflicts: z.number().int().nonnegative(),
  engine: z.literal("OR_TOOLS_CP_SAT"),
  engineVersion: z.string().min(1),
  objectiveUpperBound: z.number().int().nonnegative(),
  objectiveValue: z.number().nullable(),
  operationCount: z.number().int().nonnegative().max(200),
  randomSeed: z.number().int().nonnegative(),
  rawStatus: z.string().min(1),
  relativeGap: z.number().nonnegative().nullable(),
  searchWorkers: z.number().int().positive().max(8),
  timeLimitSeconds: z.number().int().positive().max(50),
  wallTimeSeconds: z.number().nonnegative(),
});

const objectiveComponentMap = z.record(z.string().min(1), z.number().int().nonnegative());
const objectiveProvenanceSchema = z.strictObject({
  coefficients: objectiveComponentMap,
  effectiveWeights: objectiveComponentMap,
  metricDefinitions: z.record(
    z.string().min(1),
    z.strictObject({
      description: z.string().min(1),
      unit: z.string().min(1),
    }),
  ),
  mode: z.enum(["BALANCED", "DELIVERY_FIRST", "HUMAN_FIRST", "COST_FIRST", "RECOVERY", "CUSTOM"]),
  precision: z.number().int().positive(),
  rawComponents: objectiveComponentMap,
  scales: z.record(z.string().min(1), z.number().int().positive()),
  scaleSource: z.string().min(1),
  totalWeightedObjective: z.number().int().nonnegative(),
  weightedContributions: objectiveComponentMap,
});

const scheduleDiagnosticSchema = z.strictObject({
  code: z.string().min(1),
  details: z.record(z.string(), z.unknown()),
  message: z.string().min(1),
});

const scheduleMetricsSchema = z.strictObject({
  completedOrders: z.number().int().nonnegative(),
  delayCostPaise: z.number().int().nonnegative(),
  machineBusyMinutes: nonnegativeMinuteMap,
  machineCostPaise: z.number().int().nonnegative(),
  machineUtilizationBp: utilizationMap,
  makespanMinutes: z.number().int().nonnegative(),
  maximumWorkerExposureIndex: z.number().int().nonnegative(),
  onTimeOrders: z.number().int().nonnegative(),
  onTimeRateBp: z.number().int().nonnegative().max(10_000),
  orderCompletionMinutes: nonnegativeMinuteMap,
  orderTardinessMinutes: nonnegativeMinuteMap,
  overtimeLabourCostPaise: z.number().int().nonnegative(),
  regularLabourCostPaise: z.number().int().nonnegative(),
  totalEstimatedCostPaise: z.number().int().nonnegative(),
  totalExactOvertimeMinutes: z.number().int().nonnegative(),
  totalExposureExcess: z.number().int().nonnegative(),
  totalExposureIndex: z.number().int().nonnegative(),
  totalOvertimeProxyMinutes: z.number().int().nonnegative(),
  totalProcessingMinutes: z.number().int().nonnegative(),
  totalSetupMinutes: z.number().int().nonnegative(),
  totalTardinessMinutes: z.number().int().nonnegative(),
  weightedTardiness: z.number().int().nonnegative(),
  workerBusyMinutes: nonnegativeMinuteMap,
  workerExactOvertimeMinutes: nonnegativeMinuteMap,
  workerExposureExcess: nonnegativeMinuteMap,
  workerExposureIndex: nonnegativeMinuteMap,
  workerOvertimeProxyMinutes: nonnegativeMinuteMap,
  workerUtilizationBp: utilizationMap,
  workloadCvBp: z.number().int().nonnegative(),
  workloadRangeBp: z.number().int().nonnegative().max(10_000),
});

export const baselineScheduleResponseSchema = z
  .strictObject({
    data: z.strictObject({
      algorithm: z.enum([
        "FCFS",
        "SPT",
        "EDD",
        "CRITICAL_RATIO",
        "CP_SAT",
        "HUMAN_CENTRIC_OPTIMIZED",
      ]),
      assignments: z.array(
        z.strictObject({
          end: z.number().int().positive(),
          machineId: z.string().min(1),
          operationId: z.string().min(1),
          processingMinutes: z.number().int().positive(),
          setupMinutes: z.number().int().nonnegative(),
          start: z.number().int().nonnegative(),
          workerId: z.string().min(1),
        }),
      ),
      diagnostics: z.array(scheduleDiagnosticSchema),
      metrics: scheduleMetricsSchema,
      objectiveProvenance: objectiveProvenanceSchema.nullable(),
      schemaVersion: z.literal("1.0"),
      solver: solverMetadataSchema.nullable(),
      status: z.enum([
        "OPTIMAL",
        "FEASIBLE",
        "INFEASIBLE",
        "TIME_LIMIT_NO_SOLUTION",
        "MODEL_INVALID",
        "FAILED",
      ]),
      unscheduledOperationIds: z.array(z.string().min(1)),
    }),
    meta: responseMetaSchema,
  })
  .superRefine((value, context) => {
    if (baselineAlgorithms.has(value.data.algorithm) && value.data.status === "OPTIMAL") {
      context.addIssue({
        code: "custom",
        message: "A dispatching-rule baseline cannot claim OPTIMAL status.",
        path: ["data", "status"],
      });
    }
    if (baselineAlgorithms.has(value.data.algorithm) && value.data.solver !== null) {
      context.addIssue({
        code: "custom",
        message: "A dispatching-rule baseline cannot report CP-SAT metadata.",
        path: ["data", "solver"],
      });
    }
    if (baselineAlgorithms.has(value.data.algorithm) && value.data.objectiveProvenance !== null) {
      context.addIssue({
        code: "custom",
        message: "A dispatching-rule baseline cannot report an optimized objective provenance.",
        path: ["data", "objectiveProvenance"],
      });
    }
  });

export type BaselineScheduleResponse = z.infer<typeof baselineScheduleResponseSchema>;

export const optimizedScheduleResponseSchema = baselineScheduleResponseSchema.superRefine(
  (value, context) => {
    if (value.data.algorithm !== "CP_SAT") {
      context.addIssue({
        code: "custom",
        message: "The optimization response must identify CP_SAT.",
        path: ["data", "algorithm"],
      });
    }
    if (value.data.solver === null) {
      context.addIssue({
        code: "custom",
        message: "The optimization response requires solver provenance.",
        path: ["data", "solver"],
      });
    }
    if (
      ["OPTIMAL", "FEASIBLE"].includes(value.data.status) &&
      value.data.objectiveProvenance === null
    ) {
      context.addIssue({
        code: "custom",
        message: "A solved optimization response requires objective provenance.",
        path: ["data", "objectiveProvenance"],
      });
    }
  },
);

export type OptimizedScheduleResponse = z.infer<typeof optimizedScheduleResponseSchema>;

const repairModeSchema = z.enum(["LOCAL_REPAIR", "FREEZE_WINDOW", "FULL_FUTURE"]);
const recoveryStateSchema = z.enum([
  "COMPLETED",
  "IN_PROGRESS",
  "AFFECTED_PENDING",
  "UNAFFECTED_PENDING",
]);
const reasonCodeSchema = z.enum([
  "MACHINE_BREAKDOWN_AVOIDANCE",
  "WORKER_ABSENCE_AVOIDANCE",
  "MATERIAL_NOT_READY",
  "URGENT_ORDER_INSERTED",
  "DOWNSTREAM_PRECEDENCE_SHIFT",
  "ALTERNATIVE_MACHINE_SELECTED",
  "QUALIFIED_WORKER_SELECTED",
  "DUE_DATE_PROTECTION",
  "OVERTIME_REDUCTION",
  "WORKLOAD_BALANCE",
  "RISK_EXPOSURE_REDUCTION",
  "STABILITY_PRESERVED",
  "FREEZE_WINDOW",
  "FULL_RESCHEDULE_TRADEOFF",
  "REWORK_INSERTED",
]);
const recoveryAssignmentSchema = z.looseObject({
  end: z.number().int().positive(),
  machineId: z.string().min(1),
  operationId: z.string().min(1),
  processingMinutes: z.number().int().positive(),
  setupMinutes: z.number().int().nonnegative(),
  start: z.number().int().nonnegative(),
  workerId: z.string().min(1),
});
const recoveryChangeSchema = z
  .strictObject({
    after: recoveryAssignmentSchema.nullable(),
    before: recoveryAssignmentSchema.nullable(),
    changed: z.boolean(),
    explanation: z.string().min(1).nullable(),
    machineChanged: z.boolean(),
    operationId: z.string().min(1),
    reasonCodes: z.array(reasonCodeSchema),
    startShiftMinutes: z.number().int().nonnegative(),
    workerChanged: z.boolean(),
  })
  .superRefine((value, context) => {
    if (value.changed && (!value.explanation || value.reasonCodes.length === 0)) {
      context.addIssue({
        code: "custom",
        message: "Every changed operation requires factual reason codes and an explanation.",
        path: ["reasonCodes"],
      });
    }
  });

export const rescheduleDataSchema = z
  .strictObject({
    changes: z.array(recoveryChangeSchema),
    executionHistory: z.array(recoveryAssignmentSchema),
    preview: z.strictObject({
      affectedOperationIds: z.array(z.string().min(1)),
      classifications: z.array(
        z.strictObject({
          affectedReasonCodes: z.array(reasonCodeSchema),
          directlyAffected: z.boolean(),
          operationId: z.string().min(1),
          state: recoveryStateSchema,
        }),
      ),
      directlyAffectedOperationIds: z.array(z.string().min(1)),
      frozenOperationIds: z.array(z.string().min(1)),
      movableOperationIds: z.array(z.string().min(1)),
    }),
    relaxationDiagnostics: z.array(
      z.looseObject({
        code: z.string().min(1),
        details: z.record(z.string(), z.unknown()),
        message: z.string().min(1),
      }),
    ),
    repairMode: repairModeSchema,
    schedule: z.looseObject({
      assignments: z.array(recoveryAssignmentSchema),
      objectiveProvenance: objectiveProvenanceSchema.nullable(),
      status: z.enum([
        "OPTIMAL",
        "FEASIBLE",
        "INFEASIBLE",
        "TIME_LIMIT_NO_SOLUTION",
        "MODEL_INVALID",
        "FAILED",
      ]),
    }),
    schemaVersion: z.literal("1.0"),
    stability: z.strictObject({
      changedOperationCount: z.number().int().nonnegative(),
      exactOvertimeChangeMinutes: z.number().int(),
      futureMakespanMinutes: z.number().int().nonnegative(),
      machineChangeCount: z.number().int().nonnegative(),
      makespanChangeMinutes: z.number().int(),
      stabilityPenalty: z.number().int().nonnegative(),
      tardinessChangeMinutes: z.number().int(),
      totalStartShiftMinutes: z.number().int().nonnegative(),
      unaffectedChangeCount: z.number().int().nonnegative(),
      workerChangeCount: z.number().int().nonnegative(),
    }),
  })
  .superRefine((value, context) => {
    const solved = ["OPTIMAL", "FEASIBLE"].includes(value.schedule.status);
    if (solved && value.schedule.objectiveProvenance === null) {
      context.addIssue({
        code: "custom",
        message: "A feasible recovery requires objective provenance.",
        path: ["schedule", "objectiveProvenance"],
      });
    }
    if (value.repairMode === "LOCAL_REPAIR" && value.stability.unaffectedChangeCount !== 0) {
      context.addIssue({
        code: "custom",
        message: "Local repair cannot report changes outside its affected set.",
        path: ["stability", "unaffectedChangeCount"],
      });
    }
    if (
      value.stability.changedOperationCount !== value.changes.filter((item) => item.changed).length
    ) {
      context.addIssue({
        code: "custom",
        message: "Changed-operation count must match the change records.",
        path: ["stability", "changedOperationCount"],
      });
    }
  });

export const rescheduleResponseSchema = z.strictObject({
  data: rescheduleDataSchema,
  meta: responseMetaSchema,
});

export const rescheduleComparisonResponseSchema = z.strictObject({
  data: z.strictObject({
    comparisonCoefficients: objectiveComponentMap,
    full: rescheduleDataSchema,
    fullComparableObjective: z.number().int().nonnegative().nullable(),
    local: rescheduleDataSchema,
    localComparableObjective: z.number().int().nonnegative().nullable(),
    recommendationReason: z.string().min(1),
    recommendedMode: repairModeSchema,
    schemaVersion: z.literal("1.0"),
    toleranceBp: z.number().int().nonnegative().max(10_000),
  }),
  meta: responseMetaSchema,
});

export type RescheduleResponse = z.infer<typeof rescheduleResponseSchema>;
export type RescheduleComparisonResponse = z.infer<typeof rescheduleComparisonResponseSchema>;

const statisticalSummarySchema = z.strictObject({
  confidenceInterval95High: z.number().nullable(),
  confidenceInterval95Low: z.number().nullable(),
  count: z.number().int().positive().max(10),
  maximum: z.number(),
  mean: z.number(),
  median: z.number(),
  minimum: z.number(),
  standardDeviation: z.number().nonnegative(),
});

const plannedSimulationComparisonSchema = z.strictObject({
  absoluteDifference: z.number(),
  confidenceInterval95High: z.number().nullable(),
  confidenceInterval95Low: z.number().nullable(),
  percentageDifference: z.number().nullable(),
  plannedValue: z.number(),
  simulatedMean: z.number(),
});

const simulatedOperationSchema = z
  .strictObject({
    actualEnd: z.number().int().positive(),
    actualStart: z.number().int().nonnegative(),
    calendarDelayMinutes: z.number().int().nonnegative(),
    machineId: z.string().min(1),
    operationId: z.string().min(1),
    plannedEnd: z.number().int().positive(),
    plannedStart: z.number().int().nonnegative(),
    resourceWaitMinutes: z.number().int().nonnegative(),
    reworkCount: z.number().int().nonnegative(),
    reworkMinutes: z.number().int().nonnegative(),
    sampledProcessingMinutes: z.number().int().positive(),
    setupMinutes: z.number().int().nonnegative(),
    workerId: z.string().min(1),
  })
  .refine((operation) => operation.actualEnd > operation.actualStart, {
    message: "Actual operation intervals must be non-empty.",
    path: ["actualEnd"],
  });

const simulationReplicationSchema = z.strictObject({
  breakdownSeed: z.number().int().nonnegative().max(4_294_967_295),
  generatedDisruptions: z.array(
    z.looseObject({
      id: z.string().min(1),
      type: z.enum([
        "MACHINE_BREAKDOWN",
        "WORKER_ABSENCE",
        "URGENT_ORDER",
        "MATERIAL_DELAY",
        "REWORK",
        "PLANNED_MAINTENANCE",
      ]),
    }),
  ),
  metrics: scheduleMetricsSchema,
  operations: z.array(simulatedOperationSchema),
  processingSeed: z.number().int().nonnegative().max(4_294_967_295),
  replication: z.number().int().nonnegative().max(9),
  reworkSeed: z.number().int().nonnegative().max(4_294_967_295),
  runtimeMilliseconds: z.number().int().nonnegative(),
  seed: z.number().int().nonnegative().max(4_294_967_295),
});

export const simulationResponseSchema = z
  .strictObject({
    data: z.strictObject({
      assumptions: z.array(z.string().min(1)),
      baseSeed: z.number().int().nonnegative().max(4_294_967_295),
      engine: z.literal("SIMPY"),
      engineVersion: z.string().min(1),
      executionPolicy: z.literal("FOLLOW_PLANNED_RESOURCE_ASSIGNMENT"),
      plannedComparisons: z.record(z.string().min(1), plannedSimulationComparisonSchema),
      plannedMetrics: scheduleMetricsSchema,
      replicationCount: z.number().int().positive().max(10),
      replications: z.array(simulationReplicationSchema).max(10),
      scenarioName: z.string().min(1).max(120),
      schemaVersion: z.literal("1.0"),
      seedDerivation: z.string().min(1),
      summaries: z.record(z.string().min(1), statisticalSummarySchema),
      warnings: z.array(scheduleDiagnosticSchema),
    }),
    meta: responseMetaSchema,
  })
  .superRefine((value, context) => {
    if (
      value.data.replications.length !== 0 &&
      value.data.replications.length !== value.data.replicationCount
    ) {
      context.addIssue({
        code: "custom",
        message: "Replication details must be complete when they are included.",
        path: ["data", "replications"],
      });
    }
    for (const [metric, summary] of Object.entries(value.data.summaries)) {
      if (summary.count !== value.data.replicationCount) {
        context.addIssue({
          code: "custom",
          message: `Summary ${metric} must cover every replication.`,
          path: ["data", "summaries", metric, "count"],
        });
      }
    }
  });

export type SimulationResponse = z.infer<typeof simulationResponseSchema>;
