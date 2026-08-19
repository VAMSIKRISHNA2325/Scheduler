import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AppContext, AuthMe } from "@/lib/app-context";
import { getFactoryDashboard, getFactoryResources, loadAppContext } from "@/lib/app-context";

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  getClaims: vi.fn(),
  getSession: vi.fn(),
  redirect: vi.fn(),
}));

vi.mock("@/lib/api/client", () => ({ apiRequest: mocks.apiRequest }));
vi.mock("@/lib/supabase/server", () => ({
  createClient: async () => ({
    auth: { getClaims: mocks.getClaims, getSession: mocks.getSession },
  }),
}));
vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));

const me: AuthMe = {
  accessState: "ACTIVE",
  memberships: [
    {
      factoryCode: "F-01",
      factoryId: "11111111-1111-4111-8111-111111111111",
      factoryName: "Demo Factory",
      factoryTimezone: "Asia/Kolkata",
      role: "ADMIN",
    },
  ],
  user: {
    displayName: "Approved Admin",
    email: "admin@example.test",
    id: "22222222-2222-4222-8222-222222222222",
  },
};

const context: AppContext = {
  accessToken: "test-access-token",
  factory: me.memberships[0]!,
  factoryId: me.memberships[0]!.factoryId,
  me,
};

describe("application context request graph", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.getClaims.mockResolvedValue({ data: { claims: { sub: me.user.id } } });
    mocks.getSession.mockResolvedValue({
      data: { session: { access_token: context.accessToken } },
    });
  });

  it("loads identity once without requesting dashboard data", async () => {
    mocks.apiRequest.mockResolvedValue({ data: me, meta: {} });

    const loaded = await loadAppContext();

    expect(loaded).toEqual(context);
    expect(mocks.apiRequest).toHaveBeenCalledTimes(1);
    expect(mocks.apiRequest).toHaveBeenCalledWith("auth/me", {
      accessToken: context.accessToken,
      timeoutMs: 15_000,
    });
    expect(mocks.apiRequest.mock.calls.flat().join(" ")).not.toContain("factories/");
  });

  it("requests dashboard data only through its explicit loader", async () => {
    const dashboard = {
      counts: { machines: 6 },
      currentPublishedScheduleId: null,
      factory: {
        code: "F-01",
        currencyCode: "INR",
        demo: false,
        id: context.factoryId,
        name: "Demo Factory",
        role: "ADMIN",
        timezone: "Asia/Kolkata",
      },
      latestScheduleStatus: "FEASIBLE",
    };
    mocks.apiRequest.mockResolvedValue({ data: dashboard, meta: {} });

    await expect(getFactoryDashboard(context)).resolves.toEqual(dashboard);
    expect(mocks.apiRequest).toHaveBeenCalledWith(`factories/${context.factoryId}`, {
      accessToken: context.accessToken,
      timeoutMs: 15_000,
    });
  });

  it("loads each distinct resource exactly once with a shared context", async () => {
    mocks.apiRequest.mockResolvedValue({ data: [], meta: {} });

    await Promise.all([
      getFactoryResources(context, "workers"),
      getFactoryResources(context, "calendars"),
      getFactoryResources(context, "skills"),
    ]);

    expect(mocks.apiRequest).toHaveBeenCalledTimes(3);
    expect(mocks.apiRequest.mock.calls.map(([path]) => path)).toEqual([
      `factories/${context.factoryId}/workers`,
      `factories/${context.factoryId}/calendars`,
      `factories/${context.factoryId}/skills`,
    ]);
  });
});
