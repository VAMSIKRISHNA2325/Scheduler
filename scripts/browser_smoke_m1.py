"""Browser-level M1 smoke for the unauthenticated frontend shell."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from playwright.sync_api import ConsoleMessage, sync_playwright


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "frontend" / "test-results" / "m1-login.png",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    executable = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
    console_errors: list[str] = []
    response_errors: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=executable)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.set_default_timeout(60_000)

        def record_console(message: ConsoleMessage) -> None:
            if message.type == "error":
                console_errors.append(message.text)

        page.on("console", record_console)
        page.on(
            "response",
            lambda response: (
                response_errors.append(f"{response.status} {response.url}")
                if response.status >= 400
                else None
            ),
        )
        page.goto(f"{args.base_url}/login", wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_load_state("networkidle", timeout=60_000)

        assert page.get_by_role("heading", name="Sign in to the planning desk").is_visible()
        assert page.get_by_label("Email address").is_visible()
        assert page.get_by_label("Password", exact=True).is_visible()
        assert page.get_by_role("button", name="Enter planning workspace").is_visible()
        assert page.get_by_role("link", name="Skip to main content").count() == 1

        page.keyboard.press("Tab")
        assert page.locator(":focus").get_attribute("href") == "#main-content"
        page.screenshot(path=str(args.output), full_page=True)

        mobile = browser.new_page(viewport={"width": 375, "height": 812})
        mobile.set_default_timeout(60_000)
        mobile.goto(f"{args.base_url}/login", wait_until="domcontentloaded", timeout=60_000)
        mobile.wait_for_load_state("networkidle", timeout=60_000)
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert mobile.get_by_role("button", name="Enter planning workspace").is_visible()
        mobile.close()

        browser.close()

    if console_errors or response_errors:
        raise AssertionError(
            f"Browser errors: console={console_errors}; responses={response_errors}"
        )
    print(f"M1 browser smoke passed at desktop and 375px; screenshot: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
