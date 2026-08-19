import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import prettier from "prettier";

export const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const committedContract = resolve(frontendRoot, "src/lib/api/generated/schema.d.ts");

export async function generateContractText() {
  const executable = join(frontendRoot, "node_modules", "openapi-typescript", "bin", "cli.js");
  const source = resolve(frontendRoot, "../backend/openapi/openapi.json");
  const temporaryDirectory = mkdtempSync(join(tmpdir(), "scheduler-openapi-"));
  const generated = join(temporaryDirectory, "schema.d.ts");
  try {
    execFileSync(process.execPath, [executable, source, "-o", generated], {
      cwd: frontendRoot,
      stdio: "pipe",
    });
    const config = (await prettier.resolveConfig(committedContract)) ?? {};
    return prettier.format(readFileSync(generated, "utf8"), {
      ...config,
      filepath: committedContract,
    });
  } finally {
    rmSync(temporaryDirectory, { force: true, recursive: true });
  }
}
