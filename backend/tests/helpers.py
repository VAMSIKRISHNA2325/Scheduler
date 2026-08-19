from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth.jwt_verifier import SupabaseJwtVerifier
from app.auth.principal import CurrentPrincipal, FactoryMembership
from app.domain.enums import UserRole
from app.domain.models import SchedulingProblem


def encode_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class StaticJwksProvider:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.calls = 0

    def fetch(self) -> dict[str, Any]:
        self.calls += 1
        return self.payload


class JwtFactory:
    def __init__(self) -> None:
        self.private_key = rsa.generate_private_key(public_exponent=65_537, key_size=2_048)
        public_numbers = self.private_key.public_key().public_numbers()
        self.kid = "local-test-key"
        self.issuer = "http://127.0.0.1:54321/auth/v1"
        self.provider = StaticJwksProvider(
            {
                "keys": [
                    {
                        "kty": "RSA",
                        "kid": self.kid,
                        "alg": "RS256",
                        "use": "sig",
                        "n": encode_uint(public_numbers.n),
                        "e": encode_uint(public_numbers.e),
                    }
                ]
            }
        )
        self.verifier = SupabaseJwtVerifier(
            issuer=self.issuer,
            audience="authenticated",
            expected_role="authenticated",
            jwks_provider=self.provider,
        )

    def token(
        self,
        subject: UUID | None = None,
        *,
        key_id: str | None = None,
        claim_overrides: dict[str, object] | None = None,
    ) -> tuple[str, UUID]:
        resolved_subject = subject or uuid4()
        now = datetime.now(UTC)
        claims: dict[str, Any] = {
            "sub": str(resolved_subject),
            "email": "planner@example.test",
            "aud": "authenticated",
            "role": "authenticated",
            "iss": self.issuer,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        }
        claims.update(claim_overrides or {})
        return (
            jwt.encode(
                claims,
                self.private_key,
                algorithm="RS256",
                headers={"kid": key_id or self.kid},
            ),
            resolved_subject,
        )


class StaticPrincipalLoader:
    def __init__(self, principal: CurrentPrincipal | None) -> None:
        self.principal = principal

    def load(self, _auth: object) -> CurrentPrincipal | None:
        return self.principal


def principal(
    user_id: UUID,
    role: UserRole = UserRole.PLANNER,
    *,
    factory_id: UUID | None = None,
) -> CurrentPrincipal:
    return CurrentPrincipal(
        user_id=user_id,
        email="database@example.test",
        display_name="Approved Planner",
        memberships=(
            FactoryMembership(
                factory_id=factory_id or uuid4(),
                factory_code="F-01",
                factory_name="Demo Factory",
                timezone="Asia/Kolkata",
                currency_code="INR",
                role=role,
            ),
        ),
    )


def minimal_problem_payload() -> dict[str, Any]:
    return {
        "schemaVersion": "1.0",
        "metadata": {
            "schemaVersion": "1.0",
            "problemId": "problem-1",
            "planningStartUtc": "2026-08-10T00:00:00Z",
            "timezone": "Asia/Kolkata",
            "horizonMinutes": 480,
            "currentMinute": 0,
        },
        "machines": [
            {
                "id": "machine-1",
                "code": "M-01",
                "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
            }
        ],
        "workers": [
            {
                "id": "worker-1",
                "code": "W-01",
                "skills": {"CUT": 3},
                "certifications": ["SAFE"],
                "regularCapacityMinutes": 480,
                "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
            }
        ],
        "orders": [
            {
                "id": "order-1",
                "code": "O-01",
                "quantity": 1,
                "dueMinute": 240,
                "operations": [
                    {
                        "id": "operation-1",
                        "sequenceNo": 1,
                        "code": "CUT",
                        "requiredSkills": {"CUT": 2},
                        "requiredCertifications": ["SAFE"],
                        "machineOptions": [
                            {
                                "machineId": "machine-1",
                                "setupMinutes": 10,
                                "processingMinutes": 50,
                            }
                        ],
                    }
                ],
            }
        ],
    }


def minimal_problem() -> SchedulingProblem:
    return SchedulingProblem.model_validate(minimal_problem_payload())
