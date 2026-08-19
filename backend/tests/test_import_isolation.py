from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_ordinary_api_startup_does_not_import_compute_runtimes() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    probe = """
import json
import sys

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

client = TestClient(create_app(Settings(
    supabase_jwks_url='https://auth.example.test/.well-known/jwks.json',
    supabase_jwt_issuer='https://auth.example.test/auth/v1',
)))
assert client.get('/api/v1/health/live').status_code == 200
assert client.get('/api/v1/auth/me').status_code == 401
print(json.dumps({
    'ortools': any(name.startswith('ortools') for name in sys.modules),
    'pandas': 'pandas' in sys.modules,
    'simpy': any(name.startswith('simpy') for name in sys.modules),
}))
"""
    completed = subprocess.run(
        [sys.executable, "-B", "-c", probe],
        cwd=backend_root,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "ortools": False,
        "pandas": False,
        "simpy": False,
    }
