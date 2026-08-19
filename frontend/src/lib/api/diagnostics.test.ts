import { describe, expect, it } from "vitest";

import { ApiError } from "./errors";
import { displayDiagnostic, extractDiagnostics, humaniseIdentifiers } from "./diagnostics";

const knownId = "67ca5096-6de2-4a1b-8f3e-99ca2134ee70";
const unknownId = "9f00a7ce-6de2-4a1b-8f3e-99ca2134ee70";

describe("diagnostic formatting", () => {
  it("replaces known UUIDs with business codes and shortens unknown UUIDs", () => {
    expect(
      humaniseIdentifiers(`Orders ${knownId} and ${unknownId} failed.`, { [knownId]: "ORD-104" }),
    ).toBe("Orders ORD-104 and 9f00a7ce… failed.");
  });

  it("prefers a business code from diagnostic details", () => {
    expect(
      displayDiagnostic({
        code: "DUE_AFTER_HORIZON",
        message: `Order ${knownId} is due after the planning horizon.`,
        details: { orderCode: "ORD-104", orderId: knownId },
      }),
    ).toBe("DUE AFTER HORIZON: Order ORD-104 is due after the planning horizon.");
  });

  it("extracts the shared diagnostic list from an API error", () => {
    const error = new ApiError("SCHEDULE_INPUT_INVALID", "Invalid schedule.", 422, "request-1", {
      diagnostics: [{ code: "INVALID_ROUTING", message: "Operation OP10 has no machine." }],
    });

    expect(extractDiagnostics(error)).toEqual(["INVALID ROUTING: Operation OP10 has no machine."]);
    expect(extractDiagnostics(new TypeError("private detail"))).toEqual([]);
  });

  it("uses page-provided order labels for stale diagnostics without detail metadata", () => {
    const error = new ApiError("SCHEDULE_INPUT_INVALID", "Invalid schedule.", 422, "request-1", {
      diagnostics: [
        { code: "ORDER_INVALID", message: `Order ${knownId} cannot enter this schedule.` },
      ],
    });

    expect(extractDiagnostics(error, { [knownId]: "ORD-104" })).toEqual([
      "ORDER INVALID: Order ORD-104 cannot enter this schedule.",
    ]);
  });
});
