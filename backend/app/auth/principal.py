"""Database-authoritative application principals and factory authorization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.auth.jwt_verifier import AuthContext
from app.core.errors import DependencyUnavailableError
from app.domain.enums import UserRole


@dataclass(frozen=True, slots=True)
class FactoryMembership:
    factory_id: UUID
    factory_code: str
    factory_name: str
    timezone: str
    currency_code: str
    role: UserRole


@dataclass(frozen=True, slots=True)
class CurrentPrincipal:
    user_id: UUID
    email: str
    display_name: str
    memberships: tuple[FactoryMembership, ...]

    def membership_for(self, factory_id: UUID) -> FactoryMembership | None:
        return next(
            (membership for membership in self.memberships if membership.factory_id == factory_id),
            None,
        )


class PrincipalLoader(Protocol):
    def load(self, auth: AuthContext) -> CurrentPrincipal | None: ...


class SqlPrincipalLoader:
    """Load only active profile and membership rows using a short connection."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def load(self, auth: AuthContext) -> CurrentPrincipal | None:
        try:
            with self.engine.connect() as connection:
                rows = (
                    connection.execute(
                        text(
                            """
                    select
                        p.id,
                        p.email,
                        p.display_name,
                        f.id as factory_id,
                        f.code as factory_code,
                        f.name as factory_name,
                        f.timezone,
                        f.currency_code,
                        fm.role
                    from public.profiles p
                    left join public.factory_members fm
                      on fm.user_id = p.id
                     and fm.active = true
                    left join public.factories f
                      on f.id = fm.factory_id
                     and f.active = true
                    where p.id = :user_id
                      and p.active = true
                    order by f.code nulls last, f.id nulls last
                    """
                        ),
                        {"user_id": auth.subject},
                    )
                    .mappings()
                    .all()
                )
        except SQLAlchemyError as exc:
            raise DependencyUnavailableError("database") from exc
        if not rows:
            return None
        profile = rows[0]
        return CurrentPrincipal(
            user_id=UUID(str(profile["id"])),
            email=str(profile["email"]),
            display_name=str(profile["display_name"]),
            memberships=tuple(
                FactoryMembership(
                    factory_id=UUID(str(row["factory_id"])),
                    factory_code=str(row["factory_code"]),
                    factory_name=str(row["factory_name"]),
                    timezone=str(row["timezone"]),
                    currency_code=str(row["currency_code"]),
                    role=UserRole(str(row["role"])),
                )
                for row in rows
                if row["factory_id"] is not None
            ),
        )
