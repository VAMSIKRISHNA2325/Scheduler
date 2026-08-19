"""API v1 composition."""

from fastapi import APIRouter

from app.api.v1 import auth, factories, health, schedules, simulations

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(schedules.router)
router.include_router(simulations.router)
router.include_router(factories.router)
