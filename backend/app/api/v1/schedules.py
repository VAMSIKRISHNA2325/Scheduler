"""Thin scheduling HTTP routes; computation remains in pure domain services."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.contracts import ApiMeta, SuccessEnvelope
from app.auth.dependencies import get_settings, require_any_role
from app.auth.principal import CurrentPrincipal
from app.core.config import Settings
from app.domain.enums import UserRole
from app.domain.models import (
    RescheduleComparison,
    RescheduleResult,
    ReschedulingRequest,
    ScheduleResult,
    SchedulingProblem,
)
from app.services.baseline_scheduling import run_baseline
from app.services.optimization import run_optimization
from app.services.rescheduling import run_repair_comparison, run_rescheduling
from app.services.schedule_validation import ScheduleValidationData, validate_schedule

router = APIRouter(prefix="/schedules", tags=["schedules"])


@router.post("/validate", response_model=SuccessEnvelope[ScheduleValidationData])
def validate_schedule_request(
    request: Request,
    problem: SchedulingProblem,
    settings: Annotated[Settings, Depends(get_settings)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[ScheduleValidationData]:
    return SuccessEnvelope(
        data=validate_schedule(problem),
        meta=ApiMeta(
            request_id=request.state.request_id,
            app_version=settings.app_version,
        ),
    )


@router.post("/baseline", response_model=SuccessEnvelope[ScheduleResult])
def create_baseline_schedule(
    request: Request,
    problem: SchedulingProblem,
    settings: Annotated[Settings, Depends(get_settings)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[ScheduleResult]:
    return SuccessEnvelope(
        data=run_baseline(problem),
        meta=ApiMeta(
            request_id=request.state.request_id,
            app_version=settings.app_version,
        ),
    )


@router.post(
    "/optimize",
    response_model=SuccessEnvelope[ScheduleResult],
    summary="Optimize a bounded machine-worker schedule",
    description=(
        "Runs CP-SAT with unchanged hard constraints and the requested objective mode. "
        "Feasible results include reproducible objective components, scales, coefficients, "
        "contributions, human-centric metrics, and modelled paise-denominated costs."
    ),
)
def create_optimized_schedule(
    request: Request,
    problem: SchedulingProblem,
    settings: Annotated[Settings, Depends(get_settings)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[ScheduleResult]:
    return SuccessEnvelope(
        data=run_optimization(problem),
        meta=ApiMeta(
            request_id=request.state.request_id,
            app_version=settings.app_version,
        ),
    )


@router.post(
    "/reschedule",
    response_model=SuccessEnvelope[RescheduleResult],
    summary="Repair a schedule after explicit disruptions",
)
def create_rescheduled_schedule(
    request: Request,
    payload: ReschedulingRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[RescheduleResult]:
    return SuccessEnvelope(
        data=run_rescheduling(payload),
        meta=ApiMeta(request_id=request.state.request_id, app_version=settings.app_version),
    )


@router.post(
    "/reschedule/compare-strategies",
    response_model=SuccessEnvelope[RescheduleComparison],
    summary="Compare independent local and full-future repairs",
)
def compare_reschedule_strategies(
    request: Request,
    payload: ReschedulingRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[RescheduleComparison]:
    return SuccessEnvelope(
        data=run_repair_comparison(payload),
        meta=ApiMeta(request_id=request.state.request_id, app_version=settings.app_version),
    )
