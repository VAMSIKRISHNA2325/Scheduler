import { expect, test } from "@playwright/test";

test.describe("password recovery", () => {
  test("login page exposes an accessible Forgot password link", async ({ page }) => {
    await page.goto("/login");
    const link = page.getByRole("link", { name: "Forgot password?" });
    await expect(link).toBeVisible();
    await expect(link).toHaveAttribute("href", "/forgot-password");
  });

  test("forgot-password page is public, accessible and links back to sign in", async ({ page }) => {
    await page.goto("/forgot-password");
    await expect(page).toHaveURL(/\/forgot-password$/);
    await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();

    const emailField = page.getByLabel("Email address");
    await expect(emailField).toBeVisible();
    await emailField.focus();
    await expect(emailField).toBeFocused();

    await expect(page.getByRole("button", { name: "Send reset link" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Return to sign in" })).toHaveAttribute(
      "href",
      "/login",
    );
  });

  test("forgot-password validates an empty submission accessibly", async ({ page }) => {
    await page.goto("/forgot-password");
    await page.getByRole("button", { name: "Send reset link" }).click();
    await expect(page.getByText("Enter your email address.")).toBeVisible();
  });

  test("reset-password page is public and fails safely without a recovery session", async ({
    page,
  }) => {
    await page.goto("/reset-password");
    await expect(page).toHaveURL(/\/reset-password$/);
    await expect(page.getByText("This password-reset link is invalid or has expired.")).toBeVisible(
      { timeout: 12_000 },
    );
    await expect(page.getByRole("link", { name: "Request a new reset link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  test("protected application routes still redirect to login while recovery pages stay public", async ({
    page,
  }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login\?next=/);

    await page.goto("/forgot-password");
    await expect(page).toHaveURL(/\/forgot-password$/);
  });

  test.describe("mobile viewport", () => {
    test.use({ viewport: { width: 390, height: 844 } });

    test("forgot-password remains usable at mobile width", async ({ page }) => {
      await page.goto("/forgot-password");
      await expect(page.getByLabel("Email address")).toBeVisible();
      await expect(page.getByRole("button", { name: "Send reset link" })).toBeVisible();
    });

    test("reset-password remains usable at mobile width", async ({ page }) => {
      await page.goto("/reset-password");
      await expect(
        page.getByText("This password-reset link is invalid or has expired."),
      ).toBeVisible({ timeout: 12_000 });
    });
  });
});
