"""Verify local demo sign-in, FastAPI roles, invitation acceptance, and Data API denial."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings
from app.main import create_app
from scripts.seed_demo import DEMO_FACTORY_ID, DEMO_ROLES, _configured_users, required_environment
from scripts.verify_schema import database_url


def sign_in(
    client: httpx.Client,
    api_url: str,
    publishable_key: str,
    email: str,
    password: str,
) -> tuple[UUID, str]:
    response = client.post(
        f"{api_url}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": publishable_key},
        json={"email": email, "password": password},
    )
    response.raise_for_status()
    payload = response.json()
    return UUID(str(payload["user"]["id"])), str(payload["access_token"])


def assert_data_api_denied(
    client: httpx.Client,
    api_url: str,
    publishable_key: str,
    access_token: str | None,
) -> None:
    headers = {"apikey": publishable_key}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    response = client.get(
        f"{api_url}/rest/v1/machines",
        params={"select": "id", "limit": 1},
        headers=headers,
    )
    if response.status_code not in {401, 403}:
        raise RuntimeError(f"Direct operational Data API access returned {response.status_code}.")


def assert_invitation_acceptance(
    database: str,
    identities: dict[str, tuple[UUID, str]],
    configured_users: dict[str, tuple[str, str]],
) -> None:
    engine = create_engine(database, pool_pre_ping=False)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        factory_id = uuid4()
        invitation_id = uuid4()
        connection.execute(
            text(
                "insert into public.factories (id, code, name) values (:id, :code, 'Invite test')"
            ),
            {"id": factory_id, "code": f"M8-{str(factory_id)[:8].upper()}"},
        )
        connection.execute(
            text(
                """
                insert into public.membership_invites (
                    id, factory_id, email, role, invited_by_user_id, expires_at
                ) values (:id, :factory_id, :email, 'VIEWER', :invited_by, :expires_at)
                """
            ),
            {
                "id": invitation_id,
                "factory_id": factory_id,
                "email": configured_users["VIEWER"][0],
                "invited_by": identities["ADMIN"][0],
                "expires_at": datetime.now(UTC) + timedelta(hours=1),
            },
        )
        connection.execute(
            text("select public.accept_membership_invite(:invite_id, :user_id)"),
            {"invite_id": invitation_id, "user_id": identities["VIEWER"][0]},
        )
        accepted = connection.execute(
            text(
                """
                select count(*)
                from public.membership_invites invitation
                join public.factory_members membership
                  on membership.factory_id = invitation.factory_id
                 and membership.user_id = invitation.auth_user_id
                where invitation.id = :id and invitation.status = 'ACCEPTED'
                  and membership.role = 'VIEWER' and membership.active
                """
            ),
            {"id": invitation_id},
        ).scalar_one()
        if accepted != 1:
            raise RuntimeError("Trusted invitation acceptance postcondition failed.")
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def main() -> int:
    api_url = required_environment("SUPABASE_URL").rstrip("/")
    publishable_key = required_environment("SUPABASE_PUBLISHABLE_KEY")
    configured_users = _configured_users()
    database = database_url()
    identities: dict[str, tuple[UUID, str]] = {}
    with httpx.Client(timeout=15.0) as auth_client:
        for role in DEMO_ROLES:
            identities[role] = sign_in(
                auth_client,
                api_url,
                publishable_key,
                *configured_users[role],
            )
        assert_data_api_denied(auth_client, api_url, publishable_key, None)
        assert_data_api_denied(
            auth_client,
            api_url,
            publishable_key,
            identities["PLANNER"][1],
        )

    app = create_app(
        Settings(
            app_env="test",
            database_url=database,
            supabase_url=api_url,
            supabase_jwks_url=f"{api_url}/auth/v1/.well-known/jwks.json",
            supabase_jwt_issuer=f"{api_url}/auth/v1",
        )
    )
    api = TestClient(app)
    for role, (user_id, token) in identities.items():
        response = api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
        payload: dict[str, Any] = response.json()["data"]
        if payload["user"]["id"] != str(user_id):
            raise RuntimeError("FastAPI returned a different verified Auth identity.")
        memberships = payload["memberships"]
        if not any(
            item["factoryId"] == str(DEMO_FACTORY_ID) and item["role"] == role
            for item in memberships
        ):
            raise RuntimeError(f"FastAPI did not load the expected {role} membership.")

    assert_invitation_acceptance(database, identities, configured_users)
    print(
        "M8 local Auth/RLS smoke passed: 3 roles, FastAPI memberships, "
        "invitation acceptance, and anonymous/authenticated Data API denial."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
