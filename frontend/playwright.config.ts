import { defineConfig, devices } from "@playwright/test";

const hostedBaseUrl = process.env.E2E_BASE_URL;
const serverManagedExternally =
  process.env.PLAYWRIGHT_EXTERNAL_SERVER === "1" || Boolean(hostedBaseUrl);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: "html",
  use: {
    baseURL: hostedBaseUrl ?? "http://127.0.0.1:3000",
    permissions: ["clipboard-read", "clipboard-write"],
    trace: "on-first-retry",
  },
  webServer: serverManagedExternally
    ? undefined
    : {
        command: "node node_modules/next/dist/bin/next start --hostname 127.0.0.1",
        url: "http://127.0.0.1:3000/login",
        reuseExistingServer: !process.env.CI,
        timeout: 60_000,
        env: {
          NEXT_PUBLIC_APP_NAME: "Human-Centric Scheduler",
          NEXT_PUBLIC_API_BASE_URL:
            process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1",
          NEXT_PUBLIC_SUPABASE_URL:
            process.env.NEXT_PUBLIC_SUPABASE_URL ?? "http://127.0.0.1:54321",
          NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY:
            process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "local-public-test-key",
        },
      },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
