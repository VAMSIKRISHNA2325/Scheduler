"""Immutable recovery and simulation persistence around pure compute modules."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text

from app.api.v1.persistence_models import (
    PersistedRecoveryComparison,
    PersistedSimulation,
    RecoveryCreateRequest,
    RecoveryPreviewResult,
    ScheduleExecutionResult,
    SimulationCreateRequest,
)
from app.core.errors import AppError
from app.domain.canonical import canonical_json, canonical_sha256
from app.domain.enums import OperationExecutionStatus, RepairMode, ScheduleStatus
from app.domain.models import (
    PreviousAssignment,
    PreviousSchedule,
    RescheduleResult,
    ReschedulingRequest,
    ScheduledAssignment,
    ScheduleResult,
    SchedulingProblem,
    SimulationRequest,
    SimulationResult,
)
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.recovery.classification import RecoveryValidationError, classify_recovery
from app.services.problem_snapshot import build_problem_snapshot
from app.services.rescheduling import run_rescheduling
from app.services.schedule_orchestration import (
    _persist_metrics,
    enforce_active_compute_limits,
    get_schedule,
)
from app.services.simulation import run_interactive_simulation


def _hash_payload(payload: Any) -> str:
    value = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(value.encode()).hexdigest()


def _source_problem_and_schedule(
    connection: Connection,
    factory_id: UUID,
    run_id: UUID,
) -> tuple[SchedulingProblem, ScheduleResult]:
    run = (
        connection.execute(
            text(
                """
            select problem_snapshot, status
            from public.schedule_runs
            where factory_id = :factory_id and id = :run_id and status <> 'ARCHIVED'
            """
            ),
            {"factory_id": factory_id, "run_id": run_id},
        )
        .mappings()
        .one_or_none()
    )
    if run is None:
        raise AppError("NOT_FOUND", "Source schedule run was not found.", 404)
    status = ScheduleStatus(str(run["status"]))
    if status not in {ScheduleStatus.FEASIBLE, ScheduleStatus.OPTIMAL}:
        raise AppError(
            "SOURCE_SCHEDULE_NOT_FEASIBLE",
            "Recovery and simulation require a feasible source schedule.",
            422,
        )
    problem = SchedulingProblem.model_validate(run["problem_snapshot"])
    rows = (
        connection.execute(
            text(
                """
            select order_operation_id, machine_id, worker_id, planned_start_minute,
                   planned_end_minute, setup_minutes, processing_minutes
            from public.scheduled_operations
            where factory_id = :factory_id and schedule_run_id = :run_id
            order by planned_start_minute, order_operation_id
            """
            ),
            {"factory_id": factory_id, "run_id": run_id},
        )
        .mappings()
        .all()
    )
    assignments = tuple(
        ScheduledAssignment(
            operation_id=str(row["order_operation_id"]),
            machine_id=str(row["machine_id"]),
            worker_id=str(row["worker_id"]),
            start=row["planned_start_minute"],
            end=row["planned_end_minute"],
            setup_minutes=row["setup_minutes"],
            processing_minutes=row["processing_minutes"],
        )
        for row in rows
    )
    schedule = ScheduleResult(
        status=status,
        algorithm=problem.algorithm,
        assignments=assignments,
        metrics=calculate_schedule_metrics(problem, assignments),
    )
    return problem, schedule


def _recovery_request(
    problem: SchedulingProblem,
    schedule: ScheduleResult,
    source_run_id: UUID,
    request: RecoveryCreateRequest,
) -> ReschedulingRequest:
    previous = PreviousSchedule(
        schedule_run_id=str(source_run_id),
        assignments=tuple(
            PreviousAssignment(
                operation_id=item.operation_id,
                machine_id=item.machine_id,
                worker_id=item.worker_id,
                start=item.start,
                end=item.end,
                setup_minutes=item.setup_minutes,
                processing_minutes=item.processing_minutes,
                execution_status=(
                    OperationExecutionStatus.COMPLETED
                    if item.end <= request.current_minute
                    else OperationExecutionStatus.IN_PROGRESS
                    if item.start <= request.current_minute < item.end
                    else OperationExecutionStatus.PENDING
                ),
            )
            for item in schedule.assignments
        ),
    )
    recovery_problem = problem.model_copy(
        update={
            "metadata": problem.metadata.model_copy(
                update={"current_minute": request.current_minute}
            ),
            "previous_schedule": previous,
            "disruptions": request.disruptions,
        }
    )
    return ReschedulingRequest(problem=recovery_problem, recovery=request.recovery)


def _with_urgent_orders(
    connection: Connection,
    factory_id: UUID,
    problem: SchedulingProblem,
    request: RecoveryCreateRequest,
) -> SchedulingProblem:
    existing_ids = {order.id for order in problem.orders}
    urgent_ids = sorted(
        {
            UUID(disruption.order_id)
            for disruption in request.disruptions
            if disruption.type.value == "URGENT_ORDER"
            and disruption.order_id is not None
            and disruption.order_id not in existing_ids
        },
        key=str,
    )
    if not urgent_ids:
        return problem
    urgent_snapshot = build_problem_snapshot(
        connection,
        factory_id=factory_id,
        order_ids=urgent_ids,
        planning_start=problem.metadata.planning_start_utc,
        horizon_minutes=problem.metadata.horizon_minutes,
        algorithm=problem.algorithm,
        objective=problem.objective,
        solver=problem.solver,
        problem_id=f"{problem.metadata.problem_id}:urgent",
    )
    machines = {item.id: item for item in (*problem.machines, *urgent_snapshot.machines)}
    workers = {item.id: item for item in (*problem.workers, *urgent_snapshot.workers)}
    orders = {item.id: item for item in (*problem.orders, *urgent_snapshot.orders)}
    return problem.model_copy(
        update={
            "machines": tuple(machines[key] for key in sorted(machines)),
            "workers": tuple(workers[key] for key in sorted(workers)),
            "orders": tuple(orders[key] for key in sorted(orders)),
        }
    )


def preview_recovery(
    engine: Engine,
    factory_id: UUID,
    source_run_id: UUID,
    request: RecoveryCreateRequest,
) -> RecoveryPreviewResult:
    with engine.connect() as connection:
        problem, schedule = _source_problem_and_schedule(connection, factory_id, source_run_id)
        problem = _with_urgent_orders(connection, factory_id, problem, request)
    recovery_request = _recovery_request(problem, schedule, source_run_id, request)
    try:
        preview = classify_recovery(recovery_request).preview
    except RecoveryValidationError as exc:
        raise AppError(exc.code, str(exc), 422) from exc
    return RecoveryPreviewResult(preview=preview, source_schedule_run_id=source_run_id)


def _recovery_algorithm(mode: RepairMode) -> str:
    return {
        RepairMode.LOCAL_REPAIR: "LOCAL_REPAIR",
        RepairMode.FREEZE_WINDOW: "FREEZE_WINDOW_REPAIR",
        RepairMode.FULL_FUTURE: "FULL_RESCHEDULE",
    }[mode]


def run_persisted_recovery(
    engine: Engine,
    *,
    factory_id: UUID,
    source_run_id: UUID,
    user_id: UUID,
    request_id: UUID,
    idempotency_key: str,
    request: RecoveryCreateRequest,
    maximum_active_per_user: int = 1,
    maximum_active_per_factory: int = 3,
) -> ScheduleExecutionResult:
    endpoint = f"RESCHEDULE:{source_run_id}"
    request_hash = _hash_payload(request.model_dump(mode="json", by_alias=True))
    recovery_run_id = uuid4()
    reused = False
    recovery_request: ReschedulingRequest | None = None
    with engine.begin() as connection:
        existing = (
            connection.execute(
                text(
                    """
                select request_hash, status, result_id from public.idempotency_records
                where factory_id = :factory_id and user_id = :user_id
                  and endpoint = :endpoint and idempotency_key = :key for update
                """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                },
            )
            .mappings()
            .one_or_none()
        )
        if existing:
            if existing["request_hash"] != request_hash:
                raise AppError(
                    "IDEMPOTENCY_KEY_REUSED",
                    "The idempotency key was already used with a different request.",
                    409,
                )
            if existing["status"] == "COMPLETE" and existing["result_id"]:
                recovery_run_id = existing["result_id"]
                reused = True
            else:
                raise AppError("RESCHEDULE_ALREADY_RUNNING", "This recovery is active.", 409)
        if not reused:
            enforce_active_compute_limits(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                maximum_per_user=maximum_active_per_user,
                maximum_per_factory=maximum_active_per_factory,
            )
            problem, schedule = _source_problem_and_schedule(connection, factory_id, source_run_id)
            problem = _with_urgent_orders(connection, factory_id, problem, request)
            recovery_request = _recovery_request(problem, schedule, source_run_id, request)
            snapshot = recovery_request.problem
            connection.execute(
                text(
                    """
                    insert into public.idempotency_records (
                        factory_id, user_id, endpoint, idempotency_key, request_hash
                    ) values (:factory_id, :user_id, :endpoint, :key, :request_hash)
                    """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                    "request_hash": request_hash,
                },
            )
            connection.execute(
                text(
                    """
                    insert into public.schedule_runs (
                        id, factory_id, created_by_user_id, source_schedule_run_id, name,
                        algorithm, objective_mode, status, planning_start_at, horizon_minutes,
                        schema_version, algorithm_version, objective_version, input_hash,
                        problem_snapshot, parameters, objective_weights, random_seed, search_workers
                    ) values (
                        :id, :factory_id, :user_id, :source_id, :name,
                        cast(:algorithm as public.schedule_algorithm), 'RECOVERY', 'SOLVING',
                        :planning_start, :horizon, '1.0', 'recovery-1.0', 'objective-1.0',
                        :input_hash, cast(:snapshot as jsonb), cast(:parameters as jsonb),
                        cast(:weights as jsonb), :seed, :workers
                    )
                    """
                ),
                {
                    "id": recovery_run_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "source_id": source_run_id,
                    "name": request.name,
                    "algorithm": _recovery_algorithm(request.recovery.repair_mode),
                    "planning_start": snapshot.metadata.planning_start_utc,
                    "horizon": snapshot.metadata.horizon_minutes,
                    "input_hash": canonical_sha256(snapshot),
                    "snapshot": canonical_json(snapshot),
                    "parameters": json.dumps(
                        request.model_dump(mode="json", by_alias=True), sort_keys=True
                    ),
                    "weights": json.dumps(
                        snapshot.objective.weights.model_dump(mode="json", by_alias=True),
                        sort_keys=True,
                    ),
                    "seed": snapshot.solver.random_seed,
                    "workers": snapshot.solver.search_workers,
                },
            )
            for disruption in request.disruptions:
                connection.execute(
                    text(
                        """
                        insert into public.disruptions (
                            factory_id, source_schedule_run_id, created_by_user_id, type,
                            effective_start_at, effective_end_at, machine_id, worker_id,
                            order_id, order_operation_id, payload, interruption_policy
                        ) values (
                            :factory_id, :source_id, :user_id,
                            cast(:type as public.disruption_type), :start_at, :end_at,
                            :machine_id, :worker_id, :order_id, :operation_id,
                            cast(:payload as jsonb),
                            cast(:policy as public.interruption_policy)
                        )
                        """
                    ),
                    {
                        "factory_id": factory_id,
                        "source_id": source_run_id,
                        "user_id": user_id,
                        "type": disruption.type.value,
                        "start_at": snapshot.metadata.planning_start_utc
                        + timedelta(minutes=disruption.start_minute),
                        "end_at": snapshot.metadata.planning_start_utc
                        + timedelta(minutes=disruption.end_minute)
                        if disruption.end_minute is not None
                        else None,
                        "machine_id": UUID(disruption.machine_id)
                        if disruption.machine_id
                        else None,
                        "worker_id": UUID(disruption.worker_id) if disruption.worker_id else None,
                        "order_id": UUID(disruption.order_id) if disruption.order_id else None,
                        "operation_id": UUID(disruption.operation_id)
                        if disruption.operation_id
                        else None,
                        "payload": json.dumps(
                            {
                                "disruptionId": disruption.id,
                                "newMaterialReadyMinute": disruption.new_material_ready_minute,
                                "recoveryRunId": str(recovery_run_id),
                            },
                            sort_keys=True,
                        ),
                        "policy": disruption.interruption_policy.value
                        if disruption.interruption_policy
                        else None,
                    },
                )
    if reused:
        detail = get_schedule(engine, factory_id, recovery_run_id)
        return ScheduleExecutionResult(
            run=detail,
            reused_idempotency_key=True,
            solver_status=ScheduleStatus(detail.status),
        )
    if recovery_request is None:
        raise RuntimeError("Recovery snapshot was not initialized.")
    try:
        result = run_rescheduling(recovery_request)
        _persist_recovery_result(engine, factory_id, recovery_run_id, result)
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    update public.idempotency_records
                    set status = 'COMPLETE', result_type = 'SCHEDULE', result_id = :result_id
                    where factory_id = :factory_id and user_id = :user_id
                      and endpoint = :endpoint and idempotency_key = :key
                    """
                ),
                {
                    "result_id": recovery_run_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                },
            )
            connection.execute(
                text(
                    """
                    insert into public.audit_logs (
                        factory_id, user_id, action, entity_type, entity_id, request_id, summary
                    ) values (
                        :factory_id, :user_id, 'RECOVERY_COMPLETED', 'schedule_run',
                        :run_id, :request_id,
                        jsonb_build_object('sourceRunId', cast(:source_id as text))
                    )
                    """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "run_id": recovery_run_id,
                    "request_id": request_id,
                    "source_id": source_run_id,
                },
            )
    except Exception:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    update public.schedule_runs set status = 'FAILED', completed_at = now(),
                        error_code = 'RECOVERY_EXECUTION_FAILED',
                        error_message = 'Recovery execution failed.'
                    where factory_id = :factory_id and id = :run_id and status = 'SOLVING'
                    """
                ),
                {"factory_id": factory_id, "run_id": recovery_run_id},
            )
            connection.execute(
                text(
                    """
                    update public.idempotency_records set status = 'FAILED', result_id = :run_id
                    where factory_id = :factory_id and user_id = :user_id
                      and endpoint = :endpoint and idempotency_key = :key
                    """
                ),
                {
                    "run_id": recovery_run_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                },
            )
        raise
    detail = get_schedule(engine, factory_id, recovery_run_id)
    return ScheduleExecutionResult(run=detail, solver_status=ScheduleStatus(detail.status))


def _persisted_comparable_objective(
    result: ScheduleExecutionResult, coefficients: dict[str, int]
) -> int | None:
    provenance = result.run.diagnostics.get("objectiveProvenance")
    if not isinstance(provenance, dict):
        return None
    raw_components = provenance.get("rawComponents")
    if not isinstance(raw_components, dict):
        return None
    try:
        return sum(int(coefficients[key]) * int(raw_components[key]) for key in coefficients)
    except (KeyError, TypeError, ValueError):
        return None


def run_persisted_recovery_comparison(
    engine: Engine,
    *,
    factory_id: UUID,
    source_run_id: UUID,
    user_id: UUID,
    request_id: UUID,
    idempotency_key: str,
    request: RecoveryCreateRequest,
    maximum_active_per_user: int = 1,
    maximum_active_per_factory: int = 3,
) -> PersistedRecoveryComparison:
    """Persist independent local/full repairs and compare them under one coefficient map."""

    key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()
    local_request = request.model_copy(
        update={
            "name": f"{request.name} / local",
            "recovery": request.recovery.model_copy(
                update={"repair_mode": RepairMode.LOCAL_REPAIR}
            ),
        }
    )
    full_request = request.model_copy(
        update={
            "name": f"{request.name} / full",
            "recovery": request.recovery.model_copy(update={"repair_mode": RepairMode.FULL_FUTURE}),
        }
    )
    local = run_persisted_recovery(
        engine,
        factory_id=factory_id,
        source_run_id=source_run_id,
        user_id=user_id,
        request_id=request_id,
        idempotency_key=f"comparison-{key_hash}-local",
        request=local_request,
        maximum_active_per_user=maximum_active_per_user,
        maximum_active_per_factory=maximum_active_per_factory,
    )
    full = run_persisted_recovery(
        engine,
        factory_id=factory_id,
        source_run_id=source_run_id,
        user_id=user_id,
        request_id=request_id,
        idempotency_key=f"comparison-{key_hash}-full",
        request=full_request,
        maximum_active_per_user=maximum_active_per_user,
        maximum_active_per_factory=maximum_active_per_factory,
    )
    full_provenance = full.run.diagnostics.get("objectiveProvenance")
    local_provenance = local.run.diagnostics.get("objectiveProvenance")
    selected = full_provenance if isinstance(full_provenance, dict) else local_provenance
    raw_coefficients = selected.get("coefficients", {}) if isinstance(selected, dict) else {}
    coefficients = (
        {str(key): int(value) for key, value in raw_coefficients.items()}
        if isinstance(raw_coefficients, dict)
        else {}
    )
    local_value = _persisted_comparable_objective(local, coefficients)
    full_value = _persisted_comparable_objective(full, coefficients)
    tolerance = request.recovery.comparison_tolerance_bp
    if local_value is not None and full_value is None:
        recommended = RepairMode.LOCAL_REPAIR
        reason = "Local repair is feasible while full-future rescheduling is not."
    elif local_value is None and full_value is not None:
        recommended = RepairMode.FULL_FUTURE
        reason = "Local repair is infeasible; full-future rescheduling is feasible."
    elif (
        local_value is not None
        and full_value is not None
        and local_value * 10_000 <= full_value * (10_000 + tolerance)
    ):
        recommended = RepairMode.LOCAL_REPAIR
        reason = (
            "Local repair is feasible and its objective under the shared comparison coefficients "
            f"is within the configured {tolerance}-basis-point tolerance of full-future "
            "rescheduling."
        )
    elif local_value is not None and full_value is not None:
        recommended = RepairMode.FULL_FUTURE
        reason = (
            "Both strategies are feasible, but local repair exceeds the configured weighted-"
            "objective tolerance."
        )
    else:
        recommended = RepairMode.FULL_FUTURE
        reason = "Neither strategy returned a feasible schedule; no feasible recommendation exists."
    return PersistedRecoveryComparison(
        local=local,
        full=full,
        recommended_mode=recommended,
        recommendation_reason=reason,
        tolerance_bp=tolerance,
        comparison_coefficients=coefficients,
        local_comparable_objective=local_value,
        full_comparable_objective=full_value,
    )


def _persist_recovery_result(
    engine: Engine,
    factory_id: UUID,
    run_id: UUID,
    result: RescheduleResult,
) -> None:
    changes = {item.operation_id: item for item in result.changes}
    # RescheduleResult intentionally contains no database state; source order data is recovered
    # from the persisted immutable snapshot inside this fresh transaction.
    with engine.begin() as connection:
        snapshot = SchedulingProblem.model_validate(
            connection.execute(
                text(
                    "select problem_snapshot from public.schedule_runs "
                    "where factory_id = :factory_id and id = :run_id for update"
                ),
                {"factory_id": factory_id, "run_id": run_id},
            ).scalar_one()
        )
        operation_index = {
            operation.id: (UUID(order.id), operation.sequence_no, operation.risk_score)
            for order in snapshot.orders
            for operation in order.operations
        }
        if result.schedule.status in {ScheduleStatus.FEASIBLE, ScheduleStatus.OPTIMAL}:
            for assignment in result.schedule.assignments:
                order_id, sequence_no, risk_score = operation_index[assignment.operation_id]
                change = changes.get(assignment.operation_id)
                before = change.before if change else None
                connection.execute(
                    text(
                        """
                        insert into public.scheduled_operations (
                            factory_id, schedule_run_id, order_id, order_operation_id,
                            machine_id, worker_id, sequence_no, planned_start_minute,
                            planned_end_minute, setup_minutes, processing_minutes, risk_score,
                            is_frozen, previous_machine_id, previous_worker_id,
                            previous_start_minute, machine_changed, worker_changed,
                            start_shift_minutes, reason_codes, explanation
                        ) values (
                            :factory_id, :run_id, :order_id, :operation_id,
                            :machine_id, :worker_id, :sequence_no, :start, :end,
                            :setup, :processing, :risk, :frozen, :previous_machine_id,
                            :previous_worker_id, :previous_start, :machine_changed,
                            :worker_changed, :start_shift, cast(:reason_codes as jsonb),
                            :explanation
                        )
                        """
                    ),
                    {
                        "factory_id": factory_id,
                        "run_id": run_id,
                        "order_id": order_id,
                        "operation_id": UUID(assignment.operation_id),
                        "machine_id": UUID(assignment.machine_id),
                        "worker_id": UUID(assignment.worker_id),
                        "sequence_no": sequence_no,
                        "start": assignment.start,
                        "end": assignment.end,
                        "setup": assignment.setup_minutes,
                        "processing": assignment.processing_minutes,
                        "risk": risk_score,
                        "frozen": assignment.operation_id
                        in set(result.preview.frozen_operation_ids),
                        "previous_machine_id": UUID(before.machine_id) if before else None,
                        "previous_worker_id": UUID(before.worker_id) if before else None,
                        "previous_start": before.start if before else None,
                        "machine_changed": change.machine_changed if change else False,
                        "worker_changed": change.worker_changed if change else False,
                        "start_shift": change.start_shift_minutes if change else None,
                        "reason_codes": json.dumps(
                            [item.value for item in change.reason_codes] if change else []
                        ),
                        "explanation": change.explanation if change else None,
                    },
                )
            _persist_metrics(connection, run_id, factory_id, result.schedule.metrics)
        connection.execute(
            text(
                """
                update public.schedule_runs
                set status = cast(:status as public.schedule_status), completed_at = now(),
                    diagnostics = cast(:diagnostics as jsonb), solve_time_ms = :solve_time,
                    solver_status_detail = :solver_status_detail,
                    objective_value = :objective_value, best_bound = :best_bound,
                    relative_gap = :relative_gap
                where factory_id = :factory_id and id = :run_id and status = 'SOLVING'
                """
            ),
            {
                "status": result.schedule.status.value,
                "diagnostics": json.dumps(
                    {
                        "preview": result.preview.model_dump(mode="json", by_alias=True),
                        "stability": result.stability.model_dump(mode="json", by_alias=True),
                        "relaxationDiagnostics": [
                            item.model_dump(mode="json", by_alias=True)
                            for item in result.relaxation_diagnostics
                        ],
                        "metricBreakdown": result.schedule.metrics.model_dump(
                            mode="json", by_alias=True
                        ),
                        "objectiveProvenance": result.schedule.objective_provenance.model_dump(
                            mode="json", by_alias=True
                        )
                        if result.schedule.objective_provenance
                        else None,
                    },
                    sort_keys=True,
                ),
                "solve_time": round(result.schedule.solver.wall_time_seconds * 1000)
                if result.schedule.solver
                else 0,
                "solver_status_detail": result.schedule.solver.raw_status
                if result.schedule.solver
                else result.schedule.status.value,
                "objective_value": result.schedule.objective_provenance.total_weighted_objective
                if result.schedule.objective_provenance
                else None,
                "best_bound": result.schedule.solver.best_objective_bound
                if result.schedule.solver
                else None,
                "relative_gap": result.schedule.solver.relative_gap
                if result.schedule.solver
                else None,
                "factory_id": factory_id,
                "run_id": run_id,
            },
        )


def run_persisted_simulation(
    engine: Engine,
    *,
    factory_id: UUID,
    schedule_run_id: UUID,
    user_id: UUID,
    idempotency_key: str,
    request: SimulationCreateRequest,
    maximum_active_per_user: int = 1,
    maximum_active_per_factory: int = 3,
) -> PersistedSimulation:
    endpoint = f"SIMULATION:{schedule_run_id}"
    request_hash = _hash_payload(request.model_dump(mode="json", by_alias=True))
    simulation_id = uuid4()
    reused = False
    simulation_request: SimulationRequest | None = None
    with engine.begin() as connection:
        existing = (
            connection.execute(
                text(
                    """
                select request_hash, status, result_id from public.idempotency_records
                where factory_id = :factory_id and user_id = :user_id
                  and endpoint = :endpoint and idempotency_key = :key for update
                """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                },
            )
            .mappings()
            .one_or_none()
        )
        if existing:
            if existing["request_hash"] != request_hash:
                raise AppError(
                    "IDEMPOTENCY_KEY_REUSED",
                    "The idempotency key was already used with a different request.",
                    409,
                )
            if existing["status"] == "COMPLETE" and existing["result_id"]:
                simulation_id = existing["result_id"]
                reused = True
            else:
                raise AppError("SIMULATION_ALREADY_RUNNING", "This simulation is active.", 409)
        if not reused:
            enforce_active_compute_limits(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                maximum_per_user=maximum_active_per_user,
                maximum_per_factory=maximum_active_per_factory,
            )
            problem, schedule = _source_problem_and_schedule(
                connection, factory_id, schedule_run_id
            )
            simulation_request = SimulationRequest(
                scenario_name=request.scenario_name,
                problem=problem,
                schedule=schedule,
                configuration=request.configuration,
                include_replication_details=request.include_replication_details,
            )
            connection.execute(
                text(
                    """
                    insert into public.idempotency_records (
                        factory_id, user_id, endpoint, idempotency_key, request_hash
                    ) values (:factory_id, :user_id, :endpoint, :key, :request_hash)
                    """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                    "request_hash": request_hash,
                },
            )
            connection.execute(
                text(
                    """
                    insert into public.simulation_runs (
                        id, factory_id, schedule_run_id, created_by_user_id, scenario_name,
                        config, base_seed, replications, status
                    ) values (
                        :id, :factory_id, :schedule_id, :user_id, :name,
                        cast(:config as jsonb), :seed, :replications, 'RUNNING'
                    )
                    """
                ),
                {
                    "id": simulation_id,
                    "factory_id": factory_id,
                    "schedule_id": schedule_run_id,
                    "user_id": user_id,
                    "name": request.scenario_name,
                    "config": json.dumps(
                        request.configuration.model_dump(mode="json", by_alias=True),
                        sort_keys=True,
                    ),
                    "seed": request.configuration.base_seed,
                    "replications": request.configuration.replications,
                },
            )
    if reused:
        persisted = get_persisted_simulation(engine, factory_id, simulation_id)
        return persisted.model_copy(update={"reused_idempotency_key": True})
    if simulation_request is None:
        raise RuntimeError("Simulation snapshot was not initialized.")
    try:
        simulation_result = run_interactive_simulation(simulation_request)
        dumped = simulation_result.model_dump(mode="json", by_alias=True)
        details = dumped.pop("replications")
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    update public.simulation_runs
                    set status = 'COMPLETE', summary_metrics = cast(:summary as jsonb),
                        replication_details = cast(:details as jsonb), completed_at = now()
                    where factory_id = :factory_id and id = :id and status = 'RUNNING'
                    """
                ),
                {
                    "summary": json.dumps(dumped, sort_keys=True),
                    "details": json.dumps(
                        details if request.include_replication_details else [], sort_keys=True
                    ),
                    "factory_id": factory_id,
                    "id": simulation_id,
                },
            )
            connection.execute(
                text(
                    """
                    update public.idempotency_records
                    set status = 'COMPLETE', result_type = 'SIMULATION', result_id = :result_id
                    where factory_id = :factory_id and user_id = :user_id
                      and endpoint = :endpoint and idempotency_key = :key
                    """
                ),
                {
                    "result_id": simulation_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                },
            )
    except Exception:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    update public.simulation_runs
                    set status = 'FAILED', error_message = 'Simulation execution failed.',
                        completed_at = now()
                    where factory_id = :factory_id and id = :id and status = 'RUNNING'
                    """
                ),
                {"factory_id": factory_id, "id": simulation_id},
            )
            connection.execute(
                text(
                    """
                    update public.idempotency_records set status = 'FAILED', result_id = :id
                    where factory_id = :factory_id and user_id = :user_id
                      and endpoint = :endpoint and idempotency_key = :key
                    """
                ),
                {
                    "id": simulation_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "endpoint": endpoint,
                    "key": idempotency_key,
                },
            )
        raise
    return get_persisted_simulation(engine, factory_id, simulation_id)


def get_persisted_simulation(
    engine: Engine, factory_id: UUID, simulation_id: UUID
) -> PersistedSimulation:
    with engine.connect() as connection:
        row = (
            connection.execute(
                text(
                    """
                select id, factory_id, schedule_run_id, scenario_name, status, base_seed,
                       replications, summary_metrics, replication_details, started_at, completed_at
                from public.simulation_runs
                where factory_id = :factory_id and id = :id
                """
                ),
                {"factory_id": factory_id, "id": simulation_id},
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise AppError("NOT_FOUND", "Simulation run was not found.", 404)
    result = None
    if row["status"] == "COMPLETE":
        result = SimulationResult.model_validate(
            {**row["summary_metrics"], "replications": row["replication_details"] or []}
        )
    return PersistedSimulation(
        id=row["id"],
        factory_id=row["factory_id"],
        schedule_run_id=row["schedule_run_id"],
        scenario_name=row["scenario_name"],
        status=row["status"],
        base_seed=row["base_seed"],
        replications=row["replications"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        result=result,
    )
