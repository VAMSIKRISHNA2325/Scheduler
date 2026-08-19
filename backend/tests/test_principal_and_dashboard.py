from __future__ import annotations

from typing import Any, cast
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy import Engine

from app.auth.jwt_verifier import AuthContext
from app.auth.principal import SqlPrincipalLoader
from app.domain.enums import UserRole
from app.services.factory_data import get_dashboard, list_factories
from tests.helpers import principal


def database_engine_with_rows(rows: list[dict[str, Any]]) -> tuple[Engine, MagicMock]:
    engine = MagicMock(spec=Engine)
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.all.return_value = rows
    return cast(Engine, engine), connection


def test_principal_loader_uses_one_query_and_preserves_empty_membership() -> None:
    user_id = uuid4()
    engine, connection = database_engine_with_rows(
        [
            {
                "id": user_id,
                "email": "approved@example.test",
                "display_name": "Approved User",
                "factory_id": None,
                "factory_code": None,
                "factory_name": None,
                "timezone": None,
                "currency_code": None,
                "role": None,
            }
        ]
    )

    loaded = SqlPrincipalLoader(engine).load(AuthContext(user_id, None, {}))

    assert loaded is not None
    assert loaded.memberships == ()
    assert connection.execute.call_count == 1


def test_principal_loader_maps_only_active_joined_factories() -> None:
    user_id = uuid4()
    factory_id = uuid4()
    engine, connection = database_engine_with_rows(
        [
            {
                "id": user_id,
                "email": "approved@example.test",
                "display_name": "Approved User",
                "factory_id": factory_id,
                "factory_code": "SG-01",
                "factory_name": "Singapore Factory",
                "timezone": "Asia/Singapore",
                "currency_code": "SGD",
                "role": "ADMIN",
            },
            {
                "id": user_id,
                "email": "approved@example.test",
                "display_name": "Approved User",
                "factory_id": None,
                "factory_code": None,
                "factory_name": None,
                "timezone": None,
                "currency_code": None,
                "role": None,
            },
        ]
    )

    loaded = SqlPrincipalLoader(engine).load(AuthContext(user_id, None, {}))

    assert loaded is not None
    assert len(loaded.memberships) == 1
    assert loaded.memberships[0].factory_id == factory_id
    assert loaded.memberships[0].timezone == "Asia/Singapore"
    assert loaded.memberships[0].currency_code == "SGD"
    assert connection.execute.call_count == 1


def test_factory_index_uses_database_membership_context() -> None:
    approved = principal(uuid4(), UserRole.ADMIN)
    membership = approved.memberships[0]
    summaries = list_factories(approved)

    assert len(summaries) == 1
    assert summaries[0].timezone == membership.timezone
    assert summaries[0].currency_code == membership.currency_code


def test_dashboard_uses_one_statement_and_preserves_response_shape() -> None:
    factory_id = uuid4()
    published_id = uuid4()
    approved = principal(uuid4(), UserRole.PLANNER, factory_id=factory_id)
    engine = MagicMock(spec=Engine)
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "id": factory_id,
        "code": "F-01",
        "name": "Demo Factory",
        "timezone": "Asia/Kolkata",
        "currency_code": "INR",
        "calendar_count": 2,
        "machine_count": 6,
        "worker_count": 10,
        "product_count": 5,
        "order_count": 30,
        "schedule_run_count": 2,
        "disruption_count": 4,
        "latest_schedule_status": "FEASIBLE",
        "current_published_schedule_id": published_id,
    }

    dashboard = get_dashboard(cast(Engine, engine), approved, factory_id)

    assert connection.execute.call_count == 1
    assert dashboard.counts == {
        "calendars": 2,
        "machines": 6,
        "workers": 10,
        "products": 5,
        "orders": 30,
        "schedule_runs": 2,
        "disruptions": 4,
    }
    assert dashboard.current_published_schedule_id == published_id
    assert dashboard.latest_schedule_status == "FEASIBLE"
    dashboard_sql = str(connection.execute.call_args.args[0])
    assert dashboard_sql.count("status <> 'ARCHIVED'") == 3
