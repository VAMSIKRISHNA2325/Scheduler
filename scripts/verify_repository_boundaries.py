"""Fail when repository structure or dependency boundaries drift from the approved design."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_TOP_LEVEL_DIRECTORIES = {
    ".agent",
    ".github",
    "backend",
    "docs",
    "frontend",
    "scripts",
}
IGNORED_PARTS = {
    ".git",
    ".mypy_cache",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    ".temp",
    ".venv",
    ".vercel",
    "__pycache__",
    "node_modules",
    "playwright-report",
    "test-results",
}
TEXT_SUFFIXES = {
    ".cjs",
    ".css",
    ".js",
    ".json",
    ".jsx",
    ".mjs",
    ".py",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
}


def source_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    return [
        path
        for path in directory.rglob("*")
        if path.is_file()
        and path.suffix.lower() in TEXT_SUFFIXES
        and not any(part in IGNORED_PARTS for part in path.parts)
        and path.name != "AGENTS.md"
    ]


def scan(pattern: str, paths: list[Path], label: str) -> list[str]:
    expression = re.compile(pattern, flags=re.IGNORECASE)
    failures: list[str] = []
    for path in paths:
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            failures.append(f"{label}: non-UTF-8 source file {path.relative_to(ROOT)}")
            continue
        if expression.search(content):
            failures.append(f"{label}: {path.relative_to(ROOT)}")
    return failures


def main() -> int:
    failures: list[str] = []
    top_level_directories = {
        path.name for path in ROOT.iterdir() if path.is_dir() and path.name != ".git"
    }
    unexpected = sorted(top_level_directories - ALLOWED_TOP_LEVEL_DIRECTORIES)
    if unexpected:
        failures.append(f"Unexpected top-level directories: {', '.join(unexpected)}")

    for forbidden in ("apps", "packages"):
        if (ROOT / forbidden).exists():
            failures.append(f"Forbidden legacy directory exists: {forbidden}")

    frontend_files = source_files(ROOT / "frontend")
    backend_files = source_files(ROOT / "backend")
    application_files = frontend_files + backend_files

    failures.extend(
        scan(
            r"\b(sqlalchemy|ortools|psycopg|DATABASE_URL|SUPABASE_SECRET_KEY)\b",
            frontend_files,
            "Frontend backend/database dependency",
        )
    )
    failures.extend(
        scan(
            r"(?<!\bBuffer)(?<!\bArray)\.from\s*\(|\.rpc\s*\(",
            frontend_files,
            "Frontend direct operational Supabase access",
        )
    )
    failures.extend(
        scan(
            r"\b(streamlit|drizzle|next-auth|auth\.js|alembic|neon)\b",
            application_files,
            "Forbidden runtime technology",
        )
    )
    failures.extend(
        scan(
            r"\b(SOLVER_API_URL|SOLVER_SHARED_SECRET|password_hash)\b",
            application_files,
            "Forbidden legacy boundary",
        )
    )
    failures.extend(
        scan(
            (
                r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
                r"\bsb_secret_[A-Za-z0-9_-]{16,}|"
                r"\bAKIA[0-9A-Z]{16}\b|"
                r"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b|"
                r"\bpostgres(?:ql)?://[^\s:@/]+:[^\s@/]{16,}@"
            ),
            application_files,
            "Credential-shaped value committed in application source",
        )
    )

    frontend_business_api = ROOT / "frontend" / "src" / "app" / "api"
    if frontend_business_api.exists():
        failures.append("Next.js business API directory exists: frontend/src/app/api")

    migration_roots = [
        ROOT / "backend" / "alembic",
        ROOT / "backend" / "migrations",
        ROOT / "frontend" / "drizzle",
    ]
    for path in migration_roots:
        if path.exists():
            failures.append(f"Second migration history exists: {path.relative_to(ROOT)}")

    if failures:
        print("Repository boundary verification failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print(
        "Repository boundaries verified: frontend and backend are the only application roots; "
        "no forbidden dependency or legacy service boundary was found."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
