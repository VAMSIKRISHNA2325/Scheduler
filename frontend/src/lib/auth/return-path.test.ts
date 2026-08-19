import { describe, expect, it } from "vitest";

import { sanitizeReturnPath } from "./return-path";

describe("sanitizeReturnPath", () => {
  it("keeps a same-origin path", () => {
    expect(sanitizeReturnPath("/schedules?status=FEASIBLE")).toBe("/schedules?status=FEASIBLE");
  });

  it.each(["https://evil.example", "//evil.example/path", "javascript:alert(1)", null])(
    "rejects unsafe value %s",
    (value) => {
      expect(sanitizeReturnPath(value)).toBe("/dashboard");
    },
  );
});
