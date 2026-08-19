"""Create or attach one initial administrator through trusted Supabase Auth Admin access."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.seed_demo import ensure_auth_users, required_environment
from scripts.verify_schema import database_url


def require_bootstrap_gate() -> None:
    if os.environ.get("BOOTSTRAP_ADMIN_ALLOWED", "false").lower() != "true":
        raise RuntimeError(
            "Administrator bootstrap is disabled; set BOOTSTRAP_ADMIN_ALLOWED=true explicitly."
        )
    production_allowed = (
        os.environ.get("BOOTSTRAP_ADMIN_ALLOW_PRODUCTION", "false").lower() == "true"
    )
    if os.environ.get("APP_ENV", "development").lower() == "production" and not production_allowed:
        raise RuntimeError(
            "Production bootstrap additionally requires BOOTSTRAP_ADMIN_ALLOW_PRODUCTION=true."
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    require_bootstrap_gate()
    factory_code = required_environment("BOOTSTRAP_FACTORY_CODE").strip().upper()
    email = required_environment("BOOTSTRAP_ADMIN_EMAIL").strip().lower()
    password = required_environment("BOOTSTRAP_ADMIN_PASSWORD")
    if not factory_code or "@" not in email or len(password) < 8:
        raise RuntimeError("Invalid administrator bootstrap configuration.")
    if args.dry_run:
        print("Administrator bootstrap dry run passed for one redacted identity and factory code.")
        return 0

    api_url = required_environment("SUPABASE_URL").rstrip("/")
    secret_key = required_environment("SUPABASE_SECRET_KEY")
    engine = create_engine(database_url(), pool_pre_ping=False)
    try:
        with engine.connect() as connection:
            factory_id = connection.execute(
                text("select id from public.factories where code = :code and active"),
                {"code": factory_code},
            ).scalar_one_or_none()
        if factory_id is None:
            raise RuntimeError("Bootstrap target factory was not found or is inactive.")
        user_id = ensure_auth_users(
            api_url,
            secret_key,
            {"ADMIN": (email, password)},
            reset_password=args.reset_password,
        )["ADMIN"]
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    insert into public.factory_members (factory_id, user_id, role, active)
                    values (:factory_id, :user_id, 'ADMIN', true)
                    on conflict (factory_id, user_id) do update
                    set role = 'ADMIN', active = true, updated_at = statement_timestamp()
                    """
                ),
                {"factory_id": factory_id, "user_id": user_id},
            )
    finally:
        engine.dispose()
    print("Administrator bootstrap complete for one redacted Auth identity and active membership.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
