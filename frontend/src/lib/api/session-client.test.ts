import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./errors";
import { apiRequestWithSession } from "./session-client";
import { apiRequest } from "./client";
import { createClient } from "@/lib/supabase/browser";

vi.mock("./client", () => ({ apiRequest: vi.fn() }));
vi.mock("@/lib/supabase/browser", () => ({ createClient: vi.fn() }));

const currentSession = {
  data: { session: { access_token: "stale-token" } },
  error: null,
};
const refreshedSession = {
  data: { session: { access_token: "fresh-token" } },
  error: null,
};

beforeEach(() => {
  vi.mocked(apiRequest).mockReset();
  vi.mocked(createClient).mockReset();
});

describe("session API client", () => {
  it("refreshes once and retries a safe read after a backend 401", async () => {
    const getSession = vi.fn().mockResolvedValue(currentSession);
    const refreshSession = vi.fn().mockResolvedValue(refreshedSession);
    vi.mocked(createClient).mockReturnValue({ auth: { getSession, refreshSession } } as never);
    vi.mocked(apiRequest)
      .mockRejectedValueOnce(new ApiError("JWT_INVALID", "Expired", 401))
      .mockResolvedValueOnce({ data: { ok: true } });

    await expect(apiRequestWithSession("factories")).resolves.toEqual({ data: { ok: true } });
    expect(refreshSession).toHaveBeenCalledTimes(1);
    expect(apiRequest).toHaveBeenNthCalledWith(
      2,
      "factories",
      expect.objectContaining({ accessToken: "fresh-token" }),
    );
  });

  it("never automatically retries a mutation after an ambiguous 401", async () => {
    const refreshSession = vi.fn().mockResolvedValue(refreshedSession);
    vi.mocked(createClient).mockReturnValue({
      auth: { getSession: vi.fn().mockResolvedValue(currentSession), refreshSession },
    } as never);
    vi.mocked(apiRequest).mockRejectedValueOnce(new ApiError("JWT_INVALID", "Expired", 401));

    await expect(
      apiRequestWithSession("factories/factory-1/schedules", {
        body: { name: "Do not duplicate" },
        method: "POST",
      }),
    ).rejects.toMatchObject({ code: "JWT_INVALID", status: 401 });
    expect(apiRequest).toHaveBeenCalledTimes(1);
    expect(refreshSession).not.toHaveBeenCalled();
  });
});
