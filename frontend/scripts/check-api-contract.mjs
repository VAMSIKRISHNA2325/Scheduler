import { readFileSync } from "node:fs";

import { committedContract, generateContractText } from "./api-contract.mjs";

if ((await generateContractText()) !== readFileSync(committedContract, "utf8")) {
  console.error("Generated API types are stale. Run `pnpm api:generate`.");
  process.exitCode = 1;
}
