import { describe, expect, it } from "vitest";

import { ApiError } from "./errors";
import { describeFailure, toFormStatus } from "./failure";

const expectedCodes = [
  "NETWORK_REQUEST_FAILED",
  "REQUEST_TIMEOUT",
  "DEPENDENCY_UNAVAILABLE",
  "SESSION_EXPIRED",
  "UNAUTHORIZED",
  "FORBIDDEN",
  "UNEXPECTED_API_RESPONSE",
  "VALIDATION_ERROR",
  "SCHEDULE_INPUT_INVALID",
  "SCHEDULE_INPUT_NOT_FOUND",
  "SCHEDULE_ACTIVE",
  "VERSION_CONFLICT",
  "DUPLICATE_CODE",
  "ORDER_ALREADY_RELEASED",
  "NO_QUALIFIED_WORKER",
  "INVALID_ROUTING",
  "DOWNLOAD_FAILED",
  "NOT_FOUND",
  "INTERNAL_ERROR",
] as const;

describe("describeFailure", () => {
  it.each(expectedCodes)("provides cause and next-step copy for %s", (code) => {
    const failure = describeFailure(
      new ApiError(code, "Backend detail.", 422, "request-123", {
        diagnostics: [{ code: "DETAIL", message: "Inspect this operation." }],
      }),
      { subject: "Product routing" },
    );

    expect(failure.code).toBe(code);
    expect(failure.title.length).toBeGreaterThan(0);
    expect(failure.explanation.length).toBeGreaterThan(0);
    expect(failure.action.length).toBeGreaterThan(0);
    expect(failure.requestId).toBe("request-123");
    expect(failure.diagnostics).toEqual(["DETAIL: Inspect this operation."]);
  });

  it("uses honest network copy without claiming the backend is down", () => {
    const failure = describeFailure(
      new ApiError("NETWORK_REQUEST_FAILED", "Could not reach service.", 0),
    );
    const copy = `${failure.title} ${failure.explanation} ${failure.action}`.toLowerCase();

    expect(copy).not.toContain("backend unavailable");
    expect(copy).not.toContain("backend is down");
  });

  it("keeps the established duplicate-code wording", () => {
    const failure = describeFailure(new ApiError("DUPLICATE_CODE", "Duplicate.", 409), {
      subject: "Skill",
    });

    expect(`${failure.title} ${failure.explanation}`).toContain("already exists");
  });

  it("uses the backend message for an unknown structured code", () => {
    const failure = describeFailure(
      new ApiError("NEW_DOMAIN_CODE", "Specific backend cause.", 409),
    );

    expect(failure.code).toBe("NEW_DOMAIN_CODE");
    expect(failure.explanation).toBe("Specific backend cause.");
  });

  it.each(["plain string", null, new TypeError("private browser detail")])(
    "maps non-API values to a safe unexpected error",
    (value) => {
      const failure = describeFailure(value);
      expect(failure.code).toBe("UNEXPECTED_ERROR");
      expect(failure.explanation).not.toContain("private browser detail");
      expect(failure.explanation).not.toContain("plain string");
    },
  );

  it("converts a failure into form status metadata", () => {
    expect(
      toFormStatus(new ApiError("INVALID_ROUTING", "Invalid.", 422, "request-9"), "Routing"),
    ).toMatchObject({ error: true, code: "INVALID_ROUTING", requestId: "request-9" });
  });
});
