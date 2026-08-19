"""Verify the M1 browser session across local Supabase, Next.js, and FastAPI."""

from __future__ import annotations

import argparse
import os
import secrets
from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from playwright.sync_api import ConsoleMessage, Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def required_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Required local smoke-test variable is missing: {name}")
    return value


def admin_headers(secret_key: str) -> dict[str, str]:
    return {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}


def create_user(
    client: httpx.Client,
    *,
    api_url: str,
    secret_key: str,
    email: str,
    password: str,
) -> UUID:
    response = client.post(
        f"{api_url}/auth/v1/admin/users",
        headers=admin_headers(secret_key),
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"display_name": "M1 Browser Planner"},
        },
    )
    response.raise_for_status()
    return UUID(str(response.json()["id"]))


def delete_user(
    client: httpx.Client,
    *,
    engine: Engine,
    api_url: str,
    secret_key: str,
    user_id: UUID,
) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("delete from public.profiles where id = :user_id"),
            {"user_id": user_id},
        )
    user_response = client.delete(
        f"{api_url}/auth/v1/admin/users/{user_id}",
        headers=admin_headers(secret_key),
    )
    user_response.raise_for_status()


def verify_page(page: Page, *, base_url: str, email: str, password: str, output: Path) -> None:
    console_errors: list[str] = []
    failed_responses: list[str] = []

    def capture_console(message: ConsoleMessage) -> None:
        if message.type == "error":
            console_errors.append(message.text)

    page.on("console", capture_console)
    page.on(
        "response",
        lambda response: (
            failed_responses.append(f"{response.status} {response.url}")
            if response.status >= 400 and "/_next/" not in response.url
            else None
        ),
    )

    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    page.get_by_label("Email address").fill(email)
    page.get_by_role("textbox", name="Password").fill(password)
    page.get_by_role("button", name="Enter planning workspace").click()

    page.wait_for_url("**/diagnostic", wait_until="domcontentloaded", timeout=20_000)
    page.get_by_role("heading", name="Authentication boundary diagnostic").wait_for()
    try:
        page.get_by_text("Boundary verified", exact=True).wait_for(timeout=10_000)
    except PlaywrightTimeoutError as exc:
        output.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(output.with_stem(f"{output.stem}-failed")), full_page=True)
        alert = page.get_by_role("alert")
        detail = alert.inner_text() if alert.count() else "No diagnostic alert was rendered."
        raise AssertionError(f"Protected diagnostic failed: {detail}") from exc
    page.get_by_role("heading", name="Protected request accepted").wait_for()
    output.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(output), full_page=True)

    page.get_by_role("button", name="Sign out").click()
    page.wait_for_url("**/login", wait_until="domcontentloaded", timeout=20_000)
    page.get_by_role("heading", name="Sign in to the planning desk").wait_for()

    if console_errors:
        raise AssertionError(f"Browser console errors: {console_errors}")
    if failed_responses:
        raise AssertionError(f"Failed browser responses: {failed_responses}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("frontend/test-results/m1-full-stack.png"),
    )
    args = parser.parse_args()

    api_url = required_environment("LOCAL_SUPABASE_API_URL").rstrip("/")
    database_url = required_environment("LOCAL_SUPABASE_DB_URL")
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    secret_key = required_environment("LOCAL_SUPABASE_SECRET_KEY")
    executable_path = required_environment("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH")
    email = f"m1-browser-smoke-{uuid4()}@example.test"
    password = f"{secrets.token_urlsafe(24)}aA1!"
    user_id: UUID | None = None
    engine = create_engine(database_url)

    try:
        with httpx.Client(timeout=10.0) as admin_client:
            try:
                user_id = create_user(
                    admin_client,
                    api_url=api_url,
                    secret_key=secret_key,
                    email=email,
                    password=password,
                )
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=executable_path)
                    try:
                        page = browser.new_page(viewport={"width": 1440, "height": 1000})
                        verify_page(
                            page,
                            base_url=args.base_url.rstrip("/"),
                            email=email,
                            password=password,
                            output=args.output.resolve(),
                        )
                    finally:
                        browser.close()
                delete_user(
                    admin_client,
                    engine=engine,
                    api_url=api_url,
                    secret_key=secret_key,
                    user_id=user_id,
                )
                user_id = None
            finally:
                if user_id is not None:
                    with suppress(Exception):
                        delete_user(
                            admin_client,
                            engine=engine,
                            api_url=api_url,
                            secret_key=secret_key,
                            user_id=user_id,
                        )
    finally:
        engine.dispose()

    print(f"M1 full-stack browser Auth smoke passed; screenshot: {args.output.resolve()}")


if __name__ == "__main__":
    main()
