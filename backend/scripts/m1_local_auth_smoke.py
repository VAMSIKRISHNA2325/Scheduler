"""Exercise the local Supabase Auth, profile trigger, and FastAPI JWT boundary.

This script is intentionally local-only. It reads credentials from environment
variables, never prints them, and removes the disposable user it creates.
"""

from __future__ import annotations

import os
import secrets
from contextlib import suppress
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.main import create_app


def required_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Required local smoke-test variable is missing: {name}")
    return value


def admin_headers(secret_key: str) -> dict[str, str]:
    return {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}


def create_local_user(
    client: httpx.Client,
    *,
    api_url: str,
    secret_key: str,
    email: str,
    password: str,
) -> dict[str, Any]:
    response = client.post(
        f"{api_url}/auth/v1/admin/users",
        headers=admin_headers(secret_key),
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"display_name": "M1 Local Planner"},
        },
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("Supabase Auth returned an invalid create-user response.")
    return payload


def sign_in(
    client: httpx.Client,
    *,
    api_url: str,
    publishable_key: str,
    email: str,
    password: str,
) -> str:
    response = client.post(
        f"{api_url}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": publishable_key},
        json={"email": email, "password": password},
    )
    if response.is_error:
        payload = response.json()
        code = payload.get("error_code") or payload.get("code") or "unknown"
        message = payload.get("msg") or payload.get("message") or "no message"
        raise RuntimeError(
            f"Supabase password sign-in failed ({response.status_code}, {code}): {message}"
        )
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("Supabase Auth did not return an access token.")
    return token


def verify_profile_and_create_membership(engine: Engine, *, user_id: UUID, email: str) -> UUID:
    factory_id = uuid4()
    with engine.begin() as connection:
        row = (
            connection.execute(
                text(
                    """
                select email, display_name, active
                from public.profiles
                where id = :user_id
                """
                ),
                {"user_id": user_id},
            )
            .mappings()
            .one()
        )
    assert row["email"] == email
    assert row["display_name"] == "M1 Local Planner"
    assert row["active"] is True
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                insert into public.factories (id, code, name)
                values (:factory_id, :code, 'M2 Local Factory')
                """
            ),
            {"factory_id": factory_id, "code": f"M2-{str(factory_id)[:8]}"},
        )
        connection.execute(
            text(
                """
                insert into public.factory_members (factory_id, user_id, role)
                values (:factory_id, :user_id, 'PLANNER')
                """
            ),
            {"factory_id": factory_id, "user_id": user_id},
        )
    return factory_id


def delete_local_user(
    client: httpx.Client,
    *,
    engine: Engine,
    api_url: str,
    secret_key: str,
    user_id: UUID,
    factory_id: UUID,
) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                delete from public.factory_members
                where factory_id = :factory_id and user_id = :user_id
                """
            ),
            {"factory_id": factory_id, "user_id": user_id},
        )
        connection.execute(
            text("delete from public.factories where id = :factory_id"),
            {"factory_id": factory_id},
        )
        connection.execute(
            text("delete from public.profiles where id = :user_id"),
            {"user_id": user_id},
        )
    response = client.delete(
        f"{api_url}/auth/v1/admin/users/{user_id}",
        headers=admin_headers(secret_key),
    )
    response.raise_for_status()


def main() -> None:
    api_url = required_environment("LOCAL_SUPABASE_API_URL").rstrip("/")
    database_url = required_environment("LOCAL_SUPABASE_DB_URL")
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    publishable_key = required_environment("LOCAL_SUPABASE_PUBLISHABLE_KEY")
    secret_key = required_environment("LOCAL_SUPABASE_SECRET_KEY")
    email = f"m1-local-smoke-{uuid4()}@example.test"
    password = f"{secrets.token_urlsafe(24)}aA1!"

    engine = create_engine(database_url)
    user_id: UUID | None = None
    factory_id: UUID | None = None
    try:
        with httpx.Client(timeout=10.0) as auth_client:
            user = create_local_user(
                auth_client,
                api_url=api_url,
                secret_key=secret_key,
                email=email,
                password=password,
            )
            user_id = UUID(str(user["id"]))
            token = sign_in(
                auth_client,
                api_url=api_url,
                publishable_key=publishable_key,
                email=email,
                password=password,
            )

            factory_id = verify_profile_and_create_membership(engine, user_id=user_id, email=email)
            app = create_app(
                Settings(
                    database_url=database_url,
                    supabase_url=api_url,
                    supabase_jwks_url=(f"{api_url}/auth/v1/.well-known/jwks.json"),
                    supabase_jwt_issuer=f"{api_url}/auth/v1",
                )
            )
            response = TestClient(app).get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()
            assert response.json()["data"]["user"] == {
                "id": str(user_id),
                "email": email,
                "displayName": "M1 Local Planner",
            }
            assert response.json()["data"]["memberships"] == [
                {
                    "factoryId": str(factory_id),
                    "factoryCode": f"M2-{str(factory_id)[:8]}",
                    "factoryName": "M2 Local Factory",
                    "role": "PLANNER",
                }
            ]

            delete_local_user(
                auth_client,
                engine=engine,
                api_url=api_url,
                secret_key=secret_key,
                user_id=user_id,
                factory_id=factory_id,
            )
            user_id = None
            factory_id = None
    finally:
        if user_id is not None:
            with suppress(Exception), engine.begin() as connection:
                if factory_id is not None:
                    connection.execute(
                        text(
                            """
                            delete from public.factory_members
                            where factory_id = :factory_id and user_id = :user_id
                            """
                        ),
                        {"factory_id": factory_id, "user_id": user_id},
                    )
                    connection.execute(
                        text("delete from public.factories where id = :factory_id"),
                        {"factory_id": factory_id},
                    )
                connection.execute(
                    text("delete from public.profiles where id = :user_id"),
                    {"user_id": user_id},
                )
            with suppress(Exception), httpx.Client(timeout=10.0) as auth_client:
                auth_client.delete(
                    f"{api_url}/auth/v1/admin/users/{user_id}",
                    headers=admin_headers(secret_key),
                ).raise_for_status()
        engine.dispose()

    print("M2 local Auth, profile, membership, role, and FastAPI JWT smoke passed.")


if __name__ == "__main__":
    main()
