"""Run the credential-independent local quality gates from the repository root."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], workdir: Path) -> int:
    print(f"[{workdir.relative_to(ROOT) or Path('.')}] {' '.join(command)}", flush=True)
    environment = None
    if workdir == ROOT / "frontend" and command[-1] == "build":
        environment = os.environ.copy()
        environment.setdefault("NEXT_PUBLIC_APP_NAME", "Human-Centric Scheduler")
        environment.setdefault(
            "NEXT_PUBLIC_API_BASE_URL", "http://127.0.0.1:8000/api/v1"
        )
        environment.setdefault("NEXT_PUBLIC_SUPABASE_URL", "http://127.0.0.1:54321")
        environment.setdefault(
            "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "local-public-test-key"
        )
    return subprocess.run(
        command, cwd=workdir, check=False, env=environment
    ).returncode


def main() -> int:
    commands: list[tuple[list[str], Path]] = [
        ([sys.executable, "scripts/verify_repository_boundaries.py"], ROOT),
    ]
    if (ROOT / "backend" / ".venv" / "Scripts" / "python.exe").exists():
        python = str(ROOT / "backend" / ".venv" / "Scripts" / "python.exe")
        commands.extend(
            [
                ([python, "-m", "ruff", "check", "."], ROOT / "backend"),
                ([python, "-m", "ruff", "format", "--check", "."], ROOT / "backend"),
                ([python, "-m", "mypy", "app", "tests"], ROOT / "backend"),
                ([python, "-m", "pytest", "-q"], ROOT / "backend"),
                (
                    [python, "scripts/generate_analytical_fixtures.py", "--check"],
                    ROOT / "backend",
                ),
                ([python, "-m", "scripts.export_openapi", "--check"], ROOT / "backend"),
            ]
        )
    else:
        print("Backend virtual environment absent; backend checks not run.")

    pnpm = shutil.which("pnpm") or shutil.which("pnpm.cmd")
    corepack = shutil.which("corepack") or shutil.which("corepack.cmd")
    package_command = [pnpm] if pnpm else ([corepack, "pnpm"] if corepack else None)
    if package_command and (ROOT / "frontend" / "node_modules").exists():
        commands.extend(
            [
                ([*package_command, "format:check"], ROOT / "frontend"),
                ([*package_command, "lint"], ROOT / "frontend"),
                ([*package_command, "typecheck"], ROOT / "frontend"),
                ([*package_command, "test"], ROOT / "frontend"),
                ([*package_command, "api:check"], ROOT / "frontend"),
                ([*package_command, "build"], ROOT / "frontend"),
            ]
        )
    else:
        print("pnpm dependencies absent; frontend checks not run.")

    for command, workdir in commands:
        exit_code = run(command, workdir)
        if exit_code:
            return exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
