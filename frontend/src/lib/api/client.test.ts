import { z } from "zod";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiRequest, apiRequestValidated } from "./client";
import { ApiError } from "./errors";

describe("apiRequest", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("attaches bearer, request and idempotency headers", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ data: { ok: true } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await apiRequest("health", {
      method: "POST",
      body: { value: 1 },
      accessToken: "access-token",
      requestId: "1f1d9647-aad0-41eb-ae24-a358912e4f53",
      idempotencyKey: "schedule-once",
    });

    const init = fetchMock.mock.calls[0]?.[1];
    const headers = new Headers(init?.headers);
    expect(headers.get("Authorization")).toBe("Bearer access-token");
    expect(headers.get("X-Request-ID")).toBe("1f1d9647-aad0-41eb-ae24-a358912e4f53");
    expect(headers.get("Idempotency-Key")).toBe("schedule-once");
    expect(init?.body).toBe('{"value":1}');
  });

  it("maps the backend error envelope", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "FORBIDDEN",
            message: "Access denied.",
            requestId: "request-123",
          },
        }),
        { status: 403, headers: { "Content-Type": "application/json" } },
      ),
    );

    try {
      await apiRequest("protected");
      expect.unreachable("The request should have failed.");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      if (!(error instanceof ApiError)) throw error;
      expect(error.code).toBe("FORBIDDEN");
      expect(error.status).toBe(403);
      expect(error.requestId).toBe("request-123");
    }
  });

  it("maps a browser fetch TypeError without claiming the backend is unavailable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));

    await expect(apiRequest("health")).rejects.toMatchObject({
      code: "NETWORK_REQUEST_FAILED",
      message: "The browser could not reach the scheduling service.",
      status: 0,
    });
  });

  it("keeps the internal timeout when a caller signal is supplied", async () => {
    vi.useFakeTimers();
    vi.spyOn(globalThis, "fetch").mockImplementation(
      (_input, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Aborted", "AbortError")),
            { once: true },
          );
        }),
    );
    const caller = new AbortController();
    const request = apiRequest("slow", { signal: caller.signal, timeoutMs: 25 });
    const assertion = expect(request).rejects.toMatchObject({ code: "REQUEST_TIMEOUT", status: 0 });

    await vi.advanceTimersByTimeAsync(25);
    await assertion;
    expect(caller.signal.aborted).toBe(false);
  });

  it("distinguishes caller cancellation from an internal timeout", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      (_input, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Aborted", "AbortError")),
            { once: true },
          );
        }),
    );
    const caller = new AbortController();
    const request = apiRequest("cancelled", { signal: caller.signal, timeoutMs: 30_000 });

    caller.abort();
    await expect(request).rejects.toMatchObject({ code: "REQUEST_CANCELLED", status: 0 });
  });

  it("maps a schema mismatch to an API response failure", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ data: { count: "not-a-number" } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(
      apiRequestValidated("count", z.object({ data: z.object({ count: z.number() }) })),
    ).rejects.toMatchObject({ code: "UNEXPECTED_API_RESPONSE", status: 502 });
  });
});
