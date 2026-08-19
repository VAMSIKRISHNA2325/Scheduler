import { writeFileSync } from "node:fs";

import { committedContract, generateContractText } from "./api-contract.mjs";

writeFileSync(committedContract, await generateContractText(), "utf8");
