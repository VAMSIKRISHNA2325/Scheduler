"""Liveness, readiness and release-provenance endpoints."""

from __future__ import annotations

from importlib.metadata import version as package_version
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import get_settings
from app.core.config import Settings
from app.db.engine import probe_database

router = APIRouter(tags=["health"])


def success(data: dict[str, Any], request: Request, settings: Settings) -> dict[str, Any]:
    return {
        "data": data,
        "meta": {
            "requestId": request.state.request_id,
            "apiVersion": "1.0",
            "appVersion": settings.app_version,
        },
    }


@router.get("/health/live")
def live(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    return success({"status": "live", "service": "human-scheduler-backend"}, request, settings)


@router.get("/health/ready")
def ready(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    probe_database(settings)
    return success({"status": "ready", "database": "available"}, request, settings)


@router.get("/version")
def version(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> dict[str, Any]:
    from ortools.sat.python import cp_model

    return success(
        {
            "service": "human-scheduler-backend",
            "version": settings.app_version,
            "gitSha": settings.git_sha,
            "deploymentId": settings.vercel_deployment_id,
            "solver": {
                "ortoolsVersion": package_version("ortools"),
                "cpSatModule": cp_model.__name__,
            },
        },
        request,
        settings,
    )
