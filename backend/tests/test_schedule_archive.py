from __future__ import annotations

from typing import Any, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.api.v1 import factories
from app.core.config import Settings
from app.core.errors import AppError
from app.domain.enums import UserRole
from app.main import create_app
from app.services.schedule_orchestration import _load_detail, archive_schedule, list_schedules
from tests.helpers import JwtFactory, StaticPrincipalLoader, principal


def engine_with_archive_row(row: dict[str, Any] | None) -> tuple[Engine, MagicMock]:
    engine = MagicMock(spec=Engine)
    connection = engine.begin.return_value.__enter__.return_value
    selected = MagicMock()
    selected.mappings.return_value.one_or_none.return_value = row
    connection.execute.side_effect = [selected, MagicMock(), MagicMock()]
    return cast(Engine, engine), connection


def test_archive_unpublishes_run_and_records_prior_state_in_audit() -> None:
    factory_id = uuid4()
    run_id = uuid4()
    user_id = uuid4()
    request_id = uuid4()
    engine, connection = engine_with_archive_row(
        {
            "name": "Production plan",
            "status": "FEASIBLE",
            "is_published": True,
        }
    )

    archive_schedule(
        engine,
        factory_id=factory_id,
        run_id=run_id,
        user_id=user_id,
        request_id=request_id,
    )

    assert connection.execute.call_count == 3
    update_sql = str(connection.execute.call_args_list[1].args[0])
    assert "status = 'ARCHIVED'" in update_sql
    assert "is_published = false" in update_sql
    assert connection.execute.call_args_list[1].args[1] == {
        "factory_id": factory_id,
        "run_id": run_id,
    }
    audit_sql = str(connection.execute.call_args_list[2].args[0])
    audit_params = connection.execute.call_args_list[2].args[1]
    assert "SCHEDULE_ARCHIVED" in audit_sql
    assert '"previousStatus": "FEASIBLE"' in audit_params["summary"]
    assert '"wasPublished": true' in audit_params["summary"]


@pytest.mark.parametrize("status", ["CREATED", "VALIDATING", "SOLVING"])
def test_archive_rejects_an_active_schedule(status: str) -> None:
    engine, connection = engine_with_archive_row(
        {"name": "Running plan", "status": status, "is_published": False}
    )

    with pytest.raises(AppError) as raised:
        archive_schedule(
            engine,
            factory_id=uuid4(),
            run_id=uuid4(),
            user_id=uuid4(),
            request_id=uuid4(),
        )

    assert raised.value.code == "SCHEDULE_ACTIVE"
    assert raised.value.status_code == 409
    assert connection.execute.call_count == 1


def test_archive_is_idempotent_after_the_run_is_archived() -> None:
    engine, connection = engine_with_archive_row(
        {"name": "Old plan", "status": "ARCHIVED", "is_published": False}
    )

    archive_schedule(
        engine,
        factory_id=uuid4(),
        run_id=uuid4(),
        user_id=uuid4(),
        request_id=uuid4(),
    )

    assert connection.execute.call_count == 1


def test_active_schedule_list_excludes_archived_runs() -> None:
    engine = MagicMock(spec=Engine)
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.all.return_value = []

    assert list_schedules(cast(Engine, engine), uuid4()) == []

    query = str(connection.execute.call_args.args[0])
    assert "status <> 'ARCHIVED'" in query


def test_active_schedule_detail_excludes_archived_runs() -> None:
    connection = MagicMock()
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = None

    with pytest.raises(AppError) as raised:
        _load_detail(connection, uuid4(), uuid4())

    assert raised.value.code == "NOT_FOUND"
    assert "status <> 'ARCHIVED'" in str(connection.execute.call_args.args[0])


def authenticated_factory_client(
    role: UserRole, factory_id: UUID
) -> tuple[TestClient, dict[str, str], UUID]:
    jwt_factory = JwtFactory()
    token, subject = jwt_factory.token()
    app = create_app(Settings())
    app.state.jwt_verifier = jwt_factory.verifier
    app.state.principal_loader = StaticPrincipalLoader(
        principal(subject, role, factory_id=factory_id)
    )
    app.state.database_engine = MagicMock(spec=Engine)
    return TestClient(app), {"Authorization": f"Bearer {token}"}, subject


def test_admin_can_archive_but_planner_and_cross_factory_admin_cannot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory_id = uuid4()
    run_id = uuid4()
    archive = MagicMock()
    monkeypatch.setattr(factories, "archive_schedule", archive)

    admin, admin_headers, admin_id = authenticated_factory_client(UserRole.ADMIN, factory_id)
    response = admin.delete(
        f"/api/v1/factories/{factory_id}/schedules/{run_id}", headers=admin_headers
    )
    assert response.status_code == 204
    archive.assert_called_once()
    assert archive.call_args.kwargs["factory_id"] == factory_id
    assert archive.call_args.kwargs["run_id"] == run_id
    assert archive.call_args.kwargs["user_id"] == admin_id

    archive.reset_mock()
    planner, planner_headers, _ = authenticated_factory_client(UserRole.PLANNER, factory_id)
    denied = planner.delete(
        f"/api/v1/factories/{factory_id}/schedules/{run_id}", headers=planner_headers
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "FORBIDDEN"
    archive.assert_not_called()

    other_factory = uuid4()
    cross_factory, cross_factory_headers, _ = authenticated_factory_client(
        UserRole.ADMIN, factory_id
    )
    hidden = cross_factory.delete(
        f"/api/v1/factories/{other_factory}/schedules/{run_id}",
        headers=cross_factory_headers,
    )
    assert hidden.status_code == 403
    archive.assert_not_called()
