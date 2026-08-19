from __future__ import annotations

import pytest

from scripts.bootstrap_admin import require_bootstrap_gate
from scripts.seed_demo import DEMO_ROLES, _configured_users, require_seed_gate


def configure_users(monkeypatch: pytest.MonkeyPatch) -> None:
    for role in DEMO_ROLES:
        monkeypatch.setenv(f"DEMO_{role}_EMAIL", f"demo-{role.lower()}@example.test")
        monkeypatch.setenv(f"DEMO_{role}_PASSWORD", f"Local{role.title()}Password1!")


def test_demo_seed_fails_closed_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEMO_SEED_ALLOWED", raising=False)

    with pytest.raises(RuntimeError, match="disabled"):
        require_seed_gate()


def test_production_requires_a_second_explicit_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_SEED_ALLOWED", "true")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DEMO_SEED_ALLOW_PRODUCTION", raising=False)

    with pytest.raises(RuntimeError, match="DEMO_SEED_ALLOW_PRODUCTION"):
        require_seed_gate()


def test_demo_roles_require_distinct_normalized_identities(monkeypatch: pytest.MonkeyPatch) -> None:
    configure_users(monkeypatch)
    users = _configured_users()

    assert set(users) == set(DEMO_ROLES)
    assert all(email == email.lower() for email, _ in users.values())

    monkeypatch.setenv("DEMO_VIEWER_EMAIL", "demo-admin@example.test")
    with pytest.raises(RuntimeError, match="distinct"):
        _configured_users()


def test_admin_bootstrap_is_independently_gated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BOOTSTRAP_ADMIN_ALLOWED", raising=False)

    with pytest.raises(RuntimeError, match="disabled"):
        require_bootstrap_gate()
