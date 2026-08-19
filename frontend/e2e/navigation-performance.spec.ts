import { expect, test } from "@playwright/test";

const email = process.env.E2E_ADMIN_EMAIL;
const password = process.env.E2E_ADMIN_PASSWORD;
const enabled = process.env.E2E_NAVIGATION_PERFORMANCE === "1";

const destinations = [
  ["Dashboard", "/dashboard", "Production planning, with people in the model."],
  ["Orders", "/orders", "Production orders"],
  ["Schedules", "/schedules", "Schedules"],
  ["Disruptions", "/disruptions", "Disruption console"],
  ["Experiments", "/experiments", "Interactive experiments"],
  ["Machines", "/master-data/machines", "Machines"],
  ["Workers", "/master-data/workers", "Workers & capacity"],
  ["Skills", "/master-data/skills", "Skills"],
  ["Calendars", "/master-data/calendars", "Resource calendars"],
  ["Products & routings", "/master-data/products", "Products & routings"],
  ["Imports", "/imports", "Import centre"],
  ["Settings", "/settings", "Settings and access"],
  ["Audit log", "/audit", "Audit log"],
] as const;

function percentile95(values: number[]): number {
  const sorted = [...values].sort((left, right) => left - right);
  return sorted[Math.ceil(sorted.length * 0.95) - 1] ?? Number.NaN;
}

for (const variant of [
  { mobile: false, name: "desktop", viewport: { height: 900, width: 1440 } },
  { mobile: true, name: "mobile", viewport: { height: 844, width: 390 } },
] as const) {
  test.describe(`hosted sidebar navigation (${variant.name})`, () => {
    test.use({ viewport: variant.viewport });

    test(`three complete cycles meet feedback and warm p95 targets`, async ({ page }, testInfo) => {
      test.skip(
        !enabled || !email || !password,
        "Set E2E_NAVIGATION_PERFORMANCE=1 and temporary production admin credentials.",
      );
      test.setTimeout(240_000);

      await page.goto("/login");
      await page.getByLabel("Email address").fill(email ?? "");
      await page.getByRole("textbox", { name: "Password" }).fill(password ?? "");
      await page.getByRole("button", { name: "Enter planning workspace" }).click();
      await page.waitForURL("**/dashboard");
      await expect(page.locator(".role-chip")).toHaveText("ADMIN");

      const feedbackSamples: number[] = [];
      const headingSamples: number[] = [];

      for (let cycle = 0; cycle < 3; cycle += 1) {
        for (const [label, href, heading] of destinations) {
          const navigation = variant.mobile
            ? page.locator(".mobile-navigation")
            : page.locator(".sidebar");
          if (variant.mobile) {
            await navigation.locator("summary").click();
            await expect(navigation).toHaveAttribute("open", "");
          }

          const link = navigation.getByRole("link", { name: label, exact: true });
          const startedAt = Date.now();
          const feedback = page
            .waitForFunction(
              ({ destination, destinationHeading }) => {
                const pendingVisible = [
                  ...document.querySelectorAll(".nav-pending-indicator"),
                ].some(
                  (indicator) =>
                    indicator.classList.contains("is-pending") &&
                    Number.parseFloat(getComputedStyle(indicator).opacity) > 0,
                );
                const loadingVisible = Boolean(document.querySelector('main[aria-busy="true"]'));
                const headingVisible =
                  window.location.pathname === destination &&
                  [...document.querySelectorAll("h1")].some(
                    (item) => item.textContent?.trim() === destinationHeading,
                  );
                return pendingVisible || loadingVisible || headingVisible;
              },
              { destination: href, destinationHeading: heading },
              { timeout: 5_000 },
            )
            .then(() => Date.now() - startedAt);

          await link.click();
          feedbackSamples.push(await feedback);
          await expect(page).toHaveURL(new RegExp(`${href.replaceAll("/", "\\/")}$`));
          await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
          headingSamples.push(Date.now() - startedAt);
        }
      }

      const evidence = {
        cycles: 3,
        destinations: destinations.length,
        feedbackMaxMs: Math.max(...feedbackSamples),
        feedbackSamplesMs: feedbackSamples,
        headingP95Ms: percentile95(headingSamples),
        headingSamplesMs: headingSamples,
        viewport: variant,
      };
      await testInfo.attach(`navigation-${variant.name}.json`, {
        body: JSON.stringify(evidence, null, 2),
        contentType: "application/json",
      });
      console.log(`NAVIGATION_EVIDENCE ${JSON.stringify(evidence)}`);

      expect(evidence.feedbackMaxMs).toBeLessThanOrEqual(100);
      expect(evidence.headingP95Ms).toBeLessThanOrEqual(1_500);
    });
  });
}
