import { notFound, redirect } from "next/navigation";
import { describe, expect, it } from "vitest";

import { ApiError } from "./api/errors";
import { loadPageData } from "./page-data";

describe("loadPageData", () => {
  it("returns a described failure for ordinary errors", async () => {
    await expect(
      loadPageData(() => Promise.reject(new ApiError("FORBIDDEN", "Denied.", 403)), {
        subject: "Audit log",
      }),
    ).resolves.toMatchObject({ ok: false, failure: { code: "FORBIDDEN", status: 403 } });
  });

  it("rethrows redirects instead of resolving a false failure result", async () => {
    await expect(loadPageData(async () => redirect("/login"))).rejects.toMatchObject({
      digest: expect.stringContaining("NEXT_REDIRECT"),
    });
  });

  it("rethrows framework not-found errors", async () => {
    await expect(loadPageData(async () => notFound())).rejects.toMatchObject({
      digest: expect.stringContaining("NEXT_HTTP_ERROR_FALLBACK;404"),
    });
  });

  it("turns API 404s into the route not-found boundary when requested", async () => {
    await expect(
      loadPageData(() => Promise.reject(new ApiError("NOT_FOUND", "Missing.", 404)), {
        notFoundOn404: true,
      }),
    ).rejects.toMatchObject({ digest: expect.stringContaining("NEXT_HTTP_ERROR_FALLBACK;404") });
  });
});
