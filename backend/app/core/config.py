"""Typed configuration without secret-value logging."""

from __future__ import annotations

import re
from functools import cached_property

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    database_url: str | None = None
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    supabase_secret_key: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_expected_audience: str = "authenticated"
    supabase_expected_role: str = "authenticated"
    frontend_origins: str = "http://localhost:3000"
    frontend_origin_regex: str | None = None
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=30)
    db_statement_timeout_ms: int = Field(default=25_000, ge=1_000, le=120_000)
    api_max_request_bytes: int = Field(default=5_000_000, ge=1_024, le=20_000_000)
    solver_default_time_limit_seconds: int = Field(default=20, ge=1, le=50)
    solver_hard_time_limit_seconds: int = Field(default=50, ge=1, le=60)
    solver_default_search_workers: int = Field(default=2, ge=1, le=8)
    solver_max_sim_replications: int = Field(default=10, ge=1, le=100)
    max_active_solves_per_user: int = Field(default=1, ge=1, le=5)
    max_active_solves_per_factory: int = Field(default=3, ge=1, le=20)
    app_default_timezone: str = "Asia/Kolkata"
    app_currency: str = "INR"
    git_sha: str | None = None
    vercel_deployment_id: str | None = None

    @cached_property
    def cors_origins(self) -> list[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.frontend_origins.split(",")
            if origin.strip()
        ]
        if "*" in origins:
            raise ValueError(
                "FRONTEND_ORIGINS must list exact origins; wildcard CORS is forbidden."
            )
        return origins

    @model_validator(mode="after")
    def validate_security_limits(self) -> Settings:
        if self.solver_default_time_limit_seconds > self.solver_hard_time_limit_seconds:
            raise ValueError("The default solver time limit cannot exceed the hard limit.")
        if self.max_active_solves_per_user > self.max_active_solves_per_factory:
            raise ValueError("The per-user active solve limit cannot exceed the factory limit.")
        if self.frontend_origin_regex:
            try:
                re.compile(self.frontend_origin_regex)
            except re.error as exc:
                raise ValueError(
                    "FRONTEND_ORIGIN_REGEX must be a valid regular expression."
                ) from exc
            if self.app_env.lower() == "production" and (
                not self.frontend_origin_regex.startswith("^")
                or not self.frontend_origin_regex.endswith("$")
                or ".*" in self.frontend_origin_regex
            ):
                raise ValueError(
                    "Production FRONTEND_ORIGIN_REGEX must be anchored and cannot contain .*."
                )
        return self

    @property
    def auth_is_configured(self) -> bool:
        return bool(self.supabase_jwks_url and self.supabase_jwt_issuer)
