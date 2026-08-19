import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_liveness_and_version_echo_request_id() -> None:
    app = create_app(Settings(app_version="0.1.0-test"))
    client = TestClient(app)
    request_id = "d9a26a52-1297-4d56-9055-7831ff609b9b"

    live_response = client.get("/api/v1/health/live", headers={"X-Request-ID": request_id})
    version_response = client.get("/api/v1/version")

    assert live_response.status_code == 200
    assert live_response.headers["X-Request-ID"] == request_id
    assert live_response.json()["meta"]["requestId"] == request_id
    assert version_response.status_code == 200
    assert version_response.json()["data"]["solver"]["ortoolsVersion"]
    assert version_response.json()["data"]["solver"]["cpSatModule"] == "ortools.sat.python.cp_model"
    assert version_response.json()["data"]["version"] == "0.1.0-test"


def test_readiness_is_explicit_when_database_is_not_configured() -> None:
    response = TestClient(create_app(Settings(database_url=None))).get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"
    assert response.json()["error"]["details"]["dependency"] == "database configuration"


def test_body_size_guard_returns_standard_error() -> None:
    app = create_app(Settings(api_max_request_bytes=1_024))
    response = TestClient(app).post(
        "/api/v1/auth/me",
        content=b"x" * 1_025,
        headers={"Content-Length": "1025"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"
    assert response.headers["X-Request-ID"]


def test_body_size_guard_measures_body_when_content_length_is_untrusted() -> None:
    app = create_app(Settings(api_max_request_bytes=1_024))
    response = TestClient(app).post(
        "/api/v1/auth/me",
        content=b"x" * 1_025,
        headers={"Content-Length": "not-a-number"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"


def test_api_security_headers_and_exact_cors_origin() -> None:
    client = TestClient(
        create_app(Settings(frontend_origins="https://planner.example, http://127.0.0.1:3000"))
    )
    response = client.get("/health", headers={"Origin": "https://planner.example"})
    allowed_preflight = client.options(
        "/api/v1/auth/me",
        headers={
            "Access-Control-Request-Headers": "authorization",
            "Access-Control-Request-Method": "GET",
            "Origin": "https://planner.example",
        },
    )
    denied_preflight = client.options(
        "/api/v1/auth/me",
        headers={
            "Access-Control-Request-Method": "GET",
            "Origin": "https://attacker.example",
        },
    )

    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert allowed_preflight.headers["Access-Control-Allow-Origin"] == "https://planner.example"
    assert "Access-Control-Allow-Origin" not in denied_preflight.headers


def test_cors_preflight_allows_expected_version_for_optimistic_concurrency_writes() -> None:
    client = TestClient(create_app(Settings(frontend_origins="https://planner.example")))

    preflight = client.options(
        "/api/v1/factories/11111111-1111-1111-1111-111111111111/products/"
        "22222222-2222-2222-2222-222222222222",
        headers={
            "Access-Control-Request-Headers": "authorization,content-type,x-expected-version",
            "Access-Control-Request-Method": "PATCH",
            "Origin": "https://planner.example",
        },
    )

    assert preflight.headers["Access-Control-Allow-Origin"] == "https://planner.example"
    allowed_headers = preflight.headers["Access-Control-Allow-Headers"].lower()
    assert "x-expected-version" in allowed_headers


def test_wildcard_and_broad_production_cors_configuration_fail_closed() -> None:
    with pytest.raises(ValueError, match="wildcard CORS"):
        create_app(Settings(frontend_origins="*"))
    with pytest.raises(ValueError, match="must be anchored"):
        Settings(app_env="production", frontend_origin_regex="https://.*\\.vercel\\.app")
