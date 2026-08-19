import { expect, test } from "@playwright/test";

const email = process.env.E2E_PLANNER_EMAIL;
const password = process.env.E2E_PLANNER_PASSWORD;

test.describe("master data, orders, and import", () => {
  test.skip(!email || !password, "Local seeded planner credentials are required.");

  test.beforeEach(async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email address").fill(email ?? "");
    await page.getByRole("textbox", { name: "Password" }).fill(password ?? "");
    await page.getByRole("button", { name: "Enter planning workspace" }).click();
    await page.waitForURL("**/dashboard");
    await expect(
      page.getByRole("heading", { name: "Production planning, with people in the model." }),
    ).toBeVisible();
  });

  test("planner can traverse the labelled setup workflow with a keyboard", async ({ page }) => {
    const code = `E2E${Date.now()}`;
    await page.goto("/master-data/skills");
    await expect(page.getByRole("heading", { name: "Skills" })).toBeVisible();
    await page.getByLabel("Code").focus();
    await page.keyboard.type(code);
    await page.keyboard.press("Tab");
    await expect(page.getByLabel("Name")).toBeFocused();
    await page.keyboard.type("E2E keyboard skill");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("status")).toContainText("Skill created");
    await expect(page.getByRole("cell", { name: code })).toBeVisible();

    await page.goto("/master-data/calendars");
    await expect(page.getByText("Weekly preview")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Calendar exceptions" })).toBeVisible();
    await expect(page.getByLabel("Action")).toBeVisible();

    await page.goto("/master-data/machines");
    await expect(page.getByLabel("Machine code")).toBeVisible();
    await expect(page.getByLabel("Calendar")).toBeVisible();

    await page.goto("/master-data/workers");
    await expect(page.getByLabel("Worker code")).toBeVisible();
    await expect(page.getByText("Skill levels")).toBeVisible();

    await page.goto("/master-data/products");
    await expect(page.getByLabel("Product code")).toBeVisible();
    await expect(page.getByLabel("Machine option")).toBeVisible();
    await expect(page.getByLabel("Required skill")).toBeVisible();

    await page.goto("/orders");
    await expect(page.getByLabel("Order code")).toBeVisible();
    await expect(page.getByLabel("Product / current route")).toBeVisible();
  });

  test("invalid CSV preview remains atomic and released order exposes its snapshot", async ({
    page,
  }) => {
    await page.goto("/imports");
    await page.getByLabel("Data type").selectOption("skills");
    await page.locator('input[type="file"]').setInputFiles({
      name: "invalid-skills.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("code,name,description,active\r\nBROKEN,,,true\r\n"),
    });
    await page.getByRole("button", { name: "Validate file" }).click();
    await expect(page.getByText("Blocked")).toBeVisible();
    await expect(page.getByRole("button", { name: "Commit all valid rows" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Download error CSV" })).toBeVisible();

    await page.goto("/orders");
    const firstOrder = page.locator("a.table-link").first();
    await expect(firstOrder).toBeVisible();
    await firstOrder.click();
    await expect(page.getByRole("heading", { name: "Routing snapshot" })).toBeVisible();
    await expect(page.getByText("Immutable record")).toBeVisible();
  });

  test("planner validates, runs, inspects, exports, and publishes a schedule", async ({ page }) => {
    const runName = `E2E schedule ${Date.now()}`;
    await page.goto("/schedules");
    await expect(page.getByRole("heading", { name: "Schedules" })).toBeVisible();
    await page.getByRole("link", { name: "New schedule" }).click();
    await expect(page.getByRole("heading", { name: "Define the planning scope" })).toBeVisible();
    await page.getByLabel("Run name").fill(runName);
    await expect(page.locator(".order-choice input:checked")).not.toHaveCount(0);

    await page.getByRole("button", { name: /Continue/ }).click();
    await page.getByRole("radio", { name: /^EDD/ }).check();
    await page.getByRole("button", { name: /Continue/ }).click();
    await expect(page.getByText("Weight total:")).toContainText("100%");
    await page.getByRole("button", { name: /Continue/ }).click();
    await page.getByRole("button", { name: /Validate snapshot/ }).click();
    await expect(page.getByText("Validation passed")).toBeVisible();
    await page.getByRole("button", { name: /Review run/ }).click();
    await page.getByRole("button", { name: /Run schedule/ }).click();

    await page.waitForURL(/\/schedules\/[0-9a-f-]{36}$/);
    await expect(page.getByRole("heading", { name: runName })).toBeVisible();
    await expect(page.getByText("Feasible", { exact: true })).toBeVisible();
    await expect(page.getByLabel("Schedule performance indicators")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Machine production timeline" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Worker load" })).toBeVisible();
    await expect(page.getByRole("group", { name: "machine schedule Gantt chart" })).toBeVisible();
    const firstOperationMark = page
      .locator('.gantt-canvas g.trace.bars path[tabindex="0"]')
      .first();
    await expect(firstOperationMark).toHaveAttribute("aria-label", /operation.*setup.*processing/i);
    await firstOperationMark.focus();
    await expect(firstOperationMark).toBeFocused();

    await page.getByRole("tab", { name: "Operations" }).click();
    await expect(page.getByRole("heading", { name: "Scheduled operations" })).toBeVisible();
    await expect(page.getByRole("table")).toBeVisible();

    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export CSV" }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toMatch(/^schedule-.*-operations\.csv$/);

    await page.getByRole("button", { name: "Publish" }).click();
    await expect(page.getByRole("status")).toContainText("Schedule published");
    await expect(page.getByText("Published", { exact: true })).toBeVisible();

    const browserExposure = await page.evaluate(() => {
      const resourceUrls = performance
        .getEntriesByType("resource")
        .map((entry) => entry.name)
        .join("\n");
      return `${document.documentElement.textContent ?? ""}\n${resourceUrls}`;
    });
    const databaseUrlName = ["DATA", "BASE_URL"].join("");
    const backendSecretName = ["SUPABASE", "SECRET_KEY"].join("_");
    expect(browserExposure).not.toMatch(
      new RegExp(`sb_secret_|postgres(?:ql)?:\\/\\/|${databaseUrlName}|${backendSecretName}`, "i"),
    );
  });

  test("planner previews every required disruption and compares immutable repairs", async ({
    page,
  }) => {
    test.setTimeout(120_000);
    await page.goto("/disruptions");
    await expect(page.getByRole("heading", { name: "Disruption console" })).toBeVisible();
    const boundedSource = page
      .locator("tbody tr")
      .filter({ hasText: "M9 explicit transaction boundary" })
      .first();
    await expect(boundedSource).toBeVisible();
    const recoveryPath = await boundedSource
      .getByRole("link", { name: /Record disruption/ })
      .getAttribute("href");
    expect(recoveryPath).toMatch(/^\/schedules\/[0-9a-f-]{36}\/disrupt$/);

    async function openBuilder(findInProgress = false) {
      await page.goto(recoveryPath ?? "/disruptions");
      await expect(page.getByRole("heading", { name: "Capture current state" })).toBeVisible();
      const currentInput = page.getByLabel("Current minute");
      let currentMinute = 0;
      let inProgressLine = "";
      const horizon = Number((await currentInput.getAttribute("max")) ?? "4320");
      if (findInProgress) {
        for (let candidate = 0; candidate <= horizon; candidate += 15) {
          await currentInput.fill(String(candidate));
          const row = page.locator(".compact-operation-list li").first();
          if ((await row.count()) > 0) {
            currentMinute = candidate;
            inProgressLine = (await row.textContent()) ?? "";
            break;
          }
        }
        expect(inProgressLine).not.toBe("");
      } else {
        await currentInput.fill("0");
      }
      await page.getByRole("button", { name: /Add events/ }).click();
      await expect(page.getByRole("heading", { name: "Add disruptions" })).toBeVisible();
      return { currentMinute, inProgressLine };
    }

    async function assertPreview() {
      await page.getByRole("button", { name: /Preview impact/ }).click();
      await expect(
        page.getByRole("heading", { name: "Preview affected operations" }),
      ).toBeVisible();
      const direct = page
        .locator(".preview-counts article")
        .filter({ hasText: "Directly affected" })
        .locator("strong");
      await expect(direct).not.toHaveText("0");
      await expect(page.getByRole("columnheader", { name: "Reason evidence" })).toBeVisible();
    }

    const machineState = await openBuilder(true);
    await page.getByLabel("Disruption end minute").fill(String(machineState.currentMinute + 120));
    const machineOptions = await page
      .getByLabel("Affected machine")
      .locator("option")
      .evaluateAll((options) =>
        options.map((option) => ({
          label: option.textContent?.trim() ?? "",
          value: (option as HTMLOptionElement).value,
        })),
      );
    const matchingMachine = machineOptions.find((option) =>
      machineState.inProgressLine.includes(option.label),
    );
    if (matchingMachine) {
      await page.getByLabel("Affected machine").selectOption(matchingMachine.value);
    }
    await expect(page.getByText(/At least one is in progress/)).toBeVisible();
    await page.getByRole("button", { name: "Add disruption" }).click();
    await expect(page.locator(".error-panel")).toContainText("resume-remaining or restart-full");
    await page
      .getByLabel("Interruption policy")
      .selectOption("RESTART_FULL_OPERATION_AFTER_RECOVERY");
    await page.getByRole("button", { name: "Add disruption" }).click();
    await assertPreview();
    await page.getByRole("button", { name: /Choose strategy/ }).click();
    await expect(page.getByText(/Visible recommendation rule/)).toBeVisible();
    await page.getByRole("button", { name: /Run recovery/ }).click();
    await expect(page.getByText("Rule outcome")).toBeVisible({ timeout: 90_000 });
    await expect(page.locator(".recovery-result-card")).toHaveCount(2);
    await expect(page.getByText(/completed operations remained unchanged/).first()).toBeVisible();

    const workerState = await openBuilder(true);
    await page.getByLabel("Worker absence").check();
    await page.getByLabel("Disruption end minute").fill(String(workerState.currentMinute + 120));
    const workerOptions = await page
      .getByLabel("Absent worker")
      .locator("option")
      .evaluateAll((options) =>
        options.map((option) => ({
          label: option.textContent?.trim() ?? "",
          value: (option as HTMLOptionElement).value,
        })),
      );
    const matchingWorker = workerOptions.find((option) =>
      workerState.inProgressLine.includes(option.label),
    );
    if (matchingWorker) await page.getByLabel("Absent worker").selectOption(matchingWorker.value);
    await page.getByLabel("Interruption policy").selectOption("RESUME_REMAINING_AFTER_RECOVERY");
    await page.getByRole("button", { name: "Add disruption" }).click();
    await assertPreview();

    await openBuilder();
    await page.getByLabel("Material delay").check();
    await expect(page.getByLabel("New material-ready minute")).toBeVisible();
    await page.getByRole("button", { name: "Add disruption" }).click();
    await assertPreview();

    await openBuilder();
    await page.getByLabel("Urgent order").check();
    await expect(page.getByLabel("Urgent released order")).not.toHaveValue("");
    await page.getByRole("button", { name: "Add disruption" }).click();
    await assertPreview();
  });

  test("planner runs a bounded simulation and reuses its recorded seed", async ({ page }) => {
    await page.goto("/experiments");
    await expect(page.getByRole("heading", { name: "Interactive experiments" })).toBeVisible();
    await page.getByLabel("Processing distribution").selectOption("DETERMINISTIC");
    await page.getByLabel("Replications").fill("2");
    await page.getByLabel("Base seed").fill("24680");
    await page.getByLabel("Scenario name").fill("E2E deterministic simulation");
    await page.getByRole("button", { name: "Run simulation" }).click();

    await expect(page.getByRole("heading", { name: "E2E deterministic simulation" })).toBeVisible({
      timeout: 90_000,
    });
    await expect(
      page.getByRole("img", { name: "Planned versus simulated mean chart" }),
    ).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "95% CI for mean" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Replication details" })).toBeVisible();
    await expect(page.getByText("24680", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Copy and reuse seed" }).click();
    await expect(page.getByRole("button", { name: "Copied / reused" })).toBeVisible();
    await expect(page.getByLabel("Base seed")).toHaveValue("24680");
  });
});
