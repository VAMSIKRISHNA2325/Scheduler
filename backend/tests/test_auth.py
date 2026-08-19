from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import require_factory_roles
from app.core.config import Settings
from app.core.errors import AuthenticationError, ForbiddenError
from app.domain.enums import UserRole
from app.main import create_app
from tests.helpers import JwtFactory, StaticPrincipalLoader, principal


def test_verifier_and_me_return_only_database_approved_identity() -> None:
    jwt_factory = JwtFactory()
    token, subject = jwt_factory.token()
    approved = principal(subject, UserRole.PLANNER)
    app = create_app(Settings())
    app.state.jwt_verifier = jwt_factory.verifier
    app.state.principal_loader = StaticPrincipalLoader(approved)

    response = TestClient(app).get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["user"] == {
        "id": str(subject),
        "email": "database@example.test",
        "displayName": "Approved Planner",
    }
    assert response.json()["data"]["memberships"][0]["role"] == "PLANNER"
    assert response.json()["data"]["memberships"][0]["factoryTimezone"] == "Asia/Kolkata"
    assert response.json()["data"]["accessState"] == "ACTIVE"


def test_me_rejects_missing_malformed_and_inactive_principal_generically() -> None:
    jwt_factory = JwtFactory()
    token, _ = jwt_factory.token()
    app = create_app(Settings())
    app.state.jwt_verifier = jwt_factory.verifier
    app.state.principal_loader = StaticPrincipalLoader(None)
    client = TestClient(app)

    missing = client.get("/api/v1/auth/me")
    malformed = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    inactive = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "UNAUTHORIZED"
    assert malformed.status_code == 401
    assert malformed.json()["error"]["code"] == "JWT_MALFORMED"
    assert inactive.status_code == 403
    assert inactive.json()["error"] == {
        "code": "FORBIDDEN",
        "message": "You do not have permission to perform this action.",
        "requestId": inactive.headers["X-Request-ID"],
        "details": {},
    }


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": datetime.now(UTC) - timedelta(minutes=5)},
        {"nbf": datetime.now(UTC) + timedelta(minutes=5)},
        {"aud": "service_role"},
        {"iss": "https://wrong.example/auth/v1"},
        {"role": "service_role"},
        {"sub": "not-a-uuid"},
    ],
)
def test_verifier_rejects_invalid_scope_and_time_claims(overrides: dict[str, object]) -> None:
    jwt_factory = JwtFactory()
    token, _ = jwt_factory.token(claim_overrides=overrides)

    with pytest.raises(AuthenticationError) as raised:
        jwt_factory.verifier.verify(token)

    assert getattr(raised.value, "code", None) == "JWT_INVALID"


def test_jwks_cache_refreshes_on_unknown_key_without_accepting_it() -> None:
    jwt_factory = JwtFactory()
    token, _ = jwt_factory.token(key_id="rotated-key-not-published")

    with pytest.raises(AuthenticationError) as raised:
        jwt_factory.verifier.verify(token)

    assert raised.value.code == "JWT_KEY_UNKNOWN"
    assert jwt_factory.provider.calls == 2


def test_verifier_rejects_unsupported_algorithm_before_key_lookup() -> None:
    jwt_factory = JwtFactory()
    token = jwt.encode(
        {"sub": str(uuid4())},
        "test-only-secret-with-at-least-32-bytes",
        algorithm="HS256",
        headers={"kid": "symmetric-key"},
    )

    with pytest.raises(AuthenticationError) as raised:
        jwt_factory.verifier.verify(token)

    assert raised.value.code == "JWT_ALGORITHM_UNSUPPORTED"
    assert jwt_factory.provider.calls == 0


def test_factory_role_helper_uses_loaded_membership_and_hides_other_factories() -> None:
    user_id = uuid4()
    allowed_factory = uuid4()
    other_factory = uuid4()
    approved = principal(user_id, UserRole.VIEWER, factory_id=allowed_factory)
    viewer_or_above = require_factory_roles(
        UserRole.VIEWER,
        UserRole.PLANNER,
        UserRole.ADMIN,
    )
    planner_or_above = require_factory_roles(UserRole.PLANNER, UserRole.ADMIN)

    assert viewer_or_above(allowed_factory, approved) is approved
    with pytest.raises(ForbiddenError):
        viewer_or_above(other_factory, approved)
    with pytest.raises(ForbiddenError):
        planner_or_above(allowed_factory, approved)
