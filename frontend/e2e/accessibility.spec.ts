import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const email = process.env.E2E_PLANNER_EMAIL;
const password = process.env.E2E_PLANNER_PASSWORD;

async function expectNoSeriousAxeViolations(page: Page) {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const material = result.violations.filter(
    (violation) => violation.impact === "critical" || violation.impact === "serious",
  );
  expect(
    material.map((violation) => ({
      help: violation.help,
      id: violation.id,
      targets: violation.nodes.map((node) => node.target),
    })),
  ).toEqual([]);
}

test("login has no serious automated accessibility violations", async ({ page }) => {
  await page.goto("/login");
  await expectNoSeriousAxeViolations(page);
});

test("planner dashboard and evidence workspaces pass the serious accessibility scan", async ({
  page,
}) => {
  test.skip(!email || !password, "Local seeded planner credentials are required.");
  test.setTimeout(90_000);
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email ?? "");
  await page.getByRole("textbox", { name: "Password" }).fill(password ?? "");
  await page.getByRole("button", { name: "Enter planning workspace" }).click();
  await page.waitForURL("**/dashboard");

  for (const path of ["/dashboard", "/schedules", "/disruptions", "/experiments"]) {
    await page.goto(path);
    await expect(page.locator('main[aria-busy="true"]')).toHaveCount(0);
    await expect(page.getByRole("main")).toBeVisible();
    await expectNoSeriousAxeViolations(page);
  }
});
