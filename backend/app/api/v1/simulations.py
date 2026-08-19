"""Thin protected simulation routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.contracts import ApiMeta, SuccessEnvelope
from app.auth.dependencies import get_settings, require_any_role
from app.auth.principal import CurrentPrincipal
from app.core.config import Settings
from app.domain.enums import UserRole
from app.domain.models import SimulationRequest, SimulationResult
from app.services.simulation import run_interactive_simulation

router = APIRouter(prefix="/simulations", tags=["simulations"])


@router.post(
    "/run",
    response_model=SuccessEnvelope[SimulationResult],
    summary="Run a bounded reproducible schedule simulation",
    description=(
        "Runs at most ten seeded SimPy replications without mutating the deterministic schedule. "
        "Returns per-replication provenance, operational metrics and Student-t summaries."
    ),
)
def create_simulation(
    request: Request,
    payload: SimulationRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[SimulationResult]:
    return SuccessEnvelope(
        data=run_interactive_simulation(payload),
        meta=ApiMeta(request_id=request.state.request_id, app_version=settings.app_version),
    )
