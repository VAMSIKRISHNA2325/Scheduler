"""FastAPI authentication dependencies."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine

from app.auth.jwt_verifier import AuthContext, SupabaseJwtVerifier, verifier_from_settings
from app.auth.principal import CurrentPrincipal, PrincipalLoader, SqlPrincipalLoader
from app.core.config import Settings
from app.core.errors import AuthenticationError, ForbiddenError
from app.db.engine import build_engine
from app.domain.enums import UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


def get_jwt_verifier(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> SupabaseJwtVerifier:
    verifier = getattr(request.app.state, "jwt_verifier", None)
    if verifier is None:
        verifier = verifier_from_settings(settings)
        request.app.state.jwt_verifier = verifier
    return verifier


def get_auth_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    verifier: Annotated[SupabaseJwtVerifier, Depends(get_jwt_verifier)],
) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError()
    return verifier.verify(credentials.credentials)


def get_principal_loader(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> PrincipalLoader:
    loader = getattr(request.app.state, "principal_loader", None)
    if loader is None:
        engine = getattr(request.app.state, "database_engine", None)
        if engine is None:
            engine = build_engine(settings)
            request.app.state.database_engine = engine
        loader = SqlPrincipalLoader(engine)
        request.app.state.principal_loader = loader
    return loader


def get_database_engine(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> Engine:
    engine = getattr(request.app.state, "database_engine", None)
    if engine is None:
        engine = build_engine(settings)
        request.app.state.database_engine = engine
    return engine


def get_current_principal(
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    loader: Annotated[PrincipalLoader, Depends(get_principal_loader)],
) -> CurrentPrincipal:
    principal = loader.load(auth)
    if principal is None:
        raise ForbiddenError()
    return principal


def require_any_role(*allowed_roles: UserRole) -> Callable[..., CurrentPrincipal]:
    """Require at least one active membership with an allowed database role."""

    def dependency(
        principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    ) -> CurrentPrincipal:
        if not any(item.role in allowed_roles for item in principal.memberships):
            raise ForbiddenError()
        return principal

    return dependency


def require_factory_roles(*allowed_roles: UserRole) -> Callable[..., CurrentPrincipal]:
    """Authorize a path factory using only database-loaded membership state."""

    def dependency(
        factory_id: UUID,
        principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    ) -> CurrentPrincipal:
        membership = principal.membership_for(factory_id)
        if membership is None or membership.role not in allowed_roles:
            raise ForbiddenError()
        return principal

    return dependency
