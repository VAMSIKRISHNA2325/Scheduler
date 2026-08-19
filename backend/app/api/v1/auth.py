"""Authenticated identity endpoint backed by active application membership rows."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.contracts import ApiMeta, ApiModel, SuccessEnvelope
from app.auth.dependencies import get_current_principal, get_settings
from app.auth.principal import CurrentPrincipal
from app.core.config import Settings
from app.domain.enums import UserRole

router = APIRouter(prefix="/auth", tags=["auth"])


class ApprovedUser(ApiModel):
    id: UUID
    email: str
    display_name: str


class ApprovedMembership(ApiModel):
    factory_id: UUID
    factory_code: str
    factory_name: str
    factory_timezone: str
    role: UserRole


class AuthMeData(ApiModel):
    user: ApprovedUser
    memberships: tuple[ApprovedMembership, ...]
    access_state: str = "ACTIVE"


@router.get("/me", response_model=SuccessEnvelope[AuthMeData])
def me(
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessEnvelope[AuthMeData]:
    return SuccessEnvelope(
        data=AuthMeData(
            user=ApprovedUser(
                id=principal.user_id,
                email=principal.email,
                display_name=principal.display_name,
            ),
            memberships=tuple(
                ApprovedMembership(
                    factory_id=item.factory_id,
                    factory_code=item.factory_code,
                    factory_name=item.factory_name,
                    factory_timezone=item.timezone,
                    role=item.role,
                )
                for item in principal.memberships
            ),
        ),
        meta=ApiMeta(
            request_id=request.state.request_id,
            app_version=settings.app_version,
        ),
    )
