import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import process from "node:process";

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const nextCli = path.join(projectRoot, "node_modules", "next", "dist", "bin", "next");
const playwrightCli = path.join(projectRoot, "node_modules", "@playwright", "test", "cli.js");
const serverUrl = "http://127.0.0.1:3000/login";
const playwrightArguments = process.argv.slice(2);
if (playwrightArguments[0] === "--") playwrightArguments.shift();

const serverEnvironment = {
  ...process.env,
  NEXT_PUBLIC_APP_NAME: process.env.NEXT_PUBLIC_APP_NAME ?? "Human-Centric Scheduler",
  NEXT_PUBLIC_API_BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1",
  NEXT_PUBLIC_SUPABASE_URL: process.env.NEXT_PUBLIC_SUPABASE_URL ?? "http://127.0.0.1:54321",
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY:
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "local-public-test-key",
};

function runTests() {
  return spawn(process.execPath, [playwrightCli, "test", ...playwrightArguments], {
    cwd: projectRoot,
    env: { ...process.env, PLAYWRIGHT_EXTERNAL_SERVER: "1" },
    stdio: "inherit",
    windowsHide: true,
  });
}

function waitForExit(child) {
  return new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("exit", (code, signal) => resolve({ code, signal }));
  });
}

async function waitForServer(childExit) {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    const attempt = fetch(serverUrl, { signal: AbortSignal.timeout(2_000) })
      .then(() => true)
      .catch(() => false);
    const outcome = await Promise.race([
      attempt,
      childExit.then(({ code, signal }) => {
        throw new Error(`Next.js exited before readiness (code=${code}, signal=${signal}).`);
      }),
    ]);
    if (outcome) return;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Next.js did not become ready at ${serverUrl} within 60 seconds.`);
}

async function terminate(child, childExit) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  child.kill("SIGTERM");
  const stopped = await Promise.race([
    childExit.then(() => true),
    new Promise((resolve) => setTimeout(() => resolve(false), 2_000)),
  ]);
  if (stopped) return;

  if (process.platform === "win32" && child.pid) {
    const killer = spawn("taskkill", ["/pid", String(child.pid), "/t", "/f"], {
      stdio: "ignore",
      windowsHide: true,
    });
    await waitForExit(killer);
  } else {
    child.kill("SIGKILL");
  }
}

async function main() {
  if (process.env.E2E_BASE_URL) {
    const result = await waitForExit(runTests());
    return result.code ?? 1;
  }

  const server = spawn(process.execPath, [nextCli, "start", "--hostname", "127.0.0.1"], {
    cwd: projectRoot,
    env: serverEnvironment,
    stdio: "inherit",
    windowsHide: true,
  });
  const serverExit = waitForExit(server);

  try {
    await waitForServer(serverExit);
    const result = await waitForExit(runTests());
    return result.code ?? 1;
  } finally {
    await terminate(server, serverExit);
  }
}

process.exitCode = await main();
