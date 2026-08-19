"""Signature and claim verification for Supabase access tokens."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

import httpx
import jwt
from jwt import PyJWK

from app.core.config import Settings
from app.core.errors import AuthenticationError, DependencyUnavailableError

SUPPORTED_ALGORITHMS = frozenset({"RS256", "ES256"})


class JwksProvider(Protocol):
    def fetch(self) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class AuthContext:
    subject: UUID
    email: str | None
    claims: dict[str, Any]


class HttpJwksProvider:
    def __init__(self, url: str, timeout_seconds: float = 5.0) -> None:
        self.url = url
        self.timeout_seconds = timeout_seconds

    def fetch(self) -> dict[str, Any]:
        try:
            response = httpx.get(self.url, timeout=self.timeout_seconds)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise DependencyUnavailableError("Supabase Auth") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
            raise DependencyUnavailableError("Supabase Auth")
        return payload


class SupabaseJwtVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        expected_role: str = "authenticated",
        jwks_provider: JwksProvider,
        cache_ttl_seconds: int = 300,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.expected_role = expected_role
        self.jwks_provider = jwks_provider
        self.cache_ttl_seconds = cache_ttl_seconds
        self.clock = clock
        self._keys: dict[str, PyJWK] = {}
        self._expires_at = 0.0

    def _refresh(self) -> None:
        payload = self.jwks_provider.fetch()
        keys: dict[str, PyJWK] = {}
        for raw_key in payload["keys"]:
            if not isinstance(raw_key, dict) or not isinstance(raw_key.get("kid"), str):
                continue
            key = PyJWK.from_dict(raw_key)
            if key.algorithm_name in SUPPORTED_ALGORITHMS:
                keys[raw_key["kid"]] = key
        if not keys:
            raise DependencyUnavailableError("Supabase Auth")
        self._keys = keys
        self._expires_at = self.clock() + self.cache_ttl_seconds

    def _key_for(self, kid: str, algorithm: str) -> PyJWK:
        if self.clock() >= self._expires_at or not self._keys:
            self._refresh()
        key = self._keys.get(kid)
        if key is None:
            self._refresh()
            key = self._keys.get(kid)
        if key is None or key.algorithm_name != algorithm:
            raise AuthenticationError("JWT_KEY_UNKNOWN", "The access token is invalid.")
        return key

    def verify(self, token: str) -> AuthContext:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise AuthenticationError("JWT_MALFORMED", "The access token is invalid.") from exc
        algorithm = header.get("alg")
        kid = header.get("kid")
        if algorithm not in SUPPORTED_ALGORITHMS or not isinstance(kid, str):
            raise AuthenticationError("JWT_ALGORITHM_UNSUPPORTED", "The access token is invalid.")
        key = self._key_for(kid, algorithm)
        try:
            claims = jwt.decode(
                token,
                key=key.key,
                algorithms=[algorithm],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "sub"]},
                leeway=30,
            )
            subject = UUID(str(claims["sub"]))
        except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
            raise AuthenticationError(
                "JWT_INVALID", "The access token is invalid or expired."
            ) from exc
        if claims.get("role") != self.expected_role:
            raise AuthenticationError("JWT_INVALID", "The access token is invalid or expired.")
        email = claims.get("email")
        return AuthContext(
            subject=subject,
            email=email if isinstance(email, str) else None,
            claims=claims,
        )


def verifier_from_settings(settings: Settings) -> SupabaseJwtVerifier:
    if not settings.supabase_jwks_url or not settings.supabase_jwt_issuer:
        raise DependencyUnavailableError("Supabase Auth configuration")
    return SupabaseJwtVerifier(
        issuer=settings.supabase_jwt_issuer,
        audience=settings.supabase_expected_audience,
        expected_role=settings.supabase_expected_role,
        jwks_provider=HttpJwksProvider(settings.supabase_jwks_url),
    )
