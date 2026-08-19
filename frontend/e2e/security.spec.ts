import { expect, test } from "@playwright/test";

const viewerEmail = process.env.E2E_VIEWER_EMAIL;
const viewerPassword = process.env.E2E_VIEWER_PASSWORD;
const adminEmail = process.env.E2E_ADMIN_EMAIL;
const adminPassword = process.env.E2E_ADMIN_PASSWORD;

test("production responses use a nonce-based CSP and hardened headers", async ({ page }) => {
  const response = await page.goto("/login");
  expect(response).not.toBeNull();
  const headers = response?.headers() ?? {};
  const policy = headers["content-security-policy"] ?? "";
  expect(policy).toContain("script-src 'self' 'nonce-");
  expect(policy).toContain("'strict-dynamic'");
  expect(policy).toContain("object-src 'none'");
  expect(policy).not.toMatch(/script-src[^;]*'unsafe-inline'/);
  expect(policy).not.toContain("'unsafe-eval'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-frame-options"]).toBe("DENY");
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
});

test("viewer remains read-only and sign-out invalidates protected navigation", async ({ page }) => {
  test.skip(!viewerEmail || !viewerPassword, "Local seeded viewer credentials are required.");
  await page.goto("/login");
  await page.getByLabel("Email address").fill(viewerEmail ?? "");
  await page.getByRole("textbox", { name: "Password" }).fill(viewerPassword ?? "");
  await page.getByRole("button", { name: "Enter planning workspace" }).click();
  await page.waitForURL("**/dashboard");
  await expect(page.locator(".role-chip")).toHaveText("VIEWER");

  await page.goto("/schedules");
  await expect(page.getByRole("link", { name: "New schedule" })).toHaveCount(0);
  await page.goto("/schedules/new");
  await page.waitForURL("**/schedules");

  await page.goto("/disruptions");
  await expect(page.getByRole("link", { name: /Record disruption/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Open schedule/ }).first()).toBeVisible();

  await page.goto("/experiments");
  await expect(page.getByRole("button", { name: "Run simulation" })).toBeDisabled();
  await expect(page.getByText(/Viewer access is read-only/)).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.waitForURL("**/login");
  await page.goto("/dashboard");
  await page.waitForURL(/\/login\?next=%2Fdashboard/);
});

test("admin can inspect bounded audit evidence without exposing secret settings", async ({
  page,
}) => {
  test.skip(!adminEmail || !adminPassword, "Local seeded admin credentials are required.");
  await page.goto("/login");
  await page.getByLabel("Email address").fill(adminEmail ?? "");
  await page.getByRole("textbox", { name: "Password" }).fill(adminPassword ?? "");
  await page.getByRole("button", { name: "Enter planning workspace" }).click();
  await page.waitForURL("**/dashboard");
  await expect(page.locator(".role-chip")).toHaveText("ADMIN");

  await page.goto("/audit");
  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Latest factory audit entries" })).toBeVisible();

  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings and access" })).toBeVisible();
  await expect(page.getByText(/Database credentials.*server-only/)).toBeVisible();
  await expect(page.getByText(/service.role|postgresql:\/\//i)).toHaveCount(0);
});
