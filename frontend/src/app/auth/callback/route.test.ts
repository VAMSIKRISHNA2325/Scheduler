import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { GET } from "@/app/auth/callback/route";

const mocks = vi.hoisted(() => ({
  exchangeCodeForSession: vi.fn(),
}));

vi.mock("@/lib/supabase/server", () => ({
  createClient: async () => ({ auth: { exchangeCodeForSession: mocks.exchangeCodeForSession } }),
}));

beforeEach(() => {
  mocks.exchangeCodeForSession.mockReset();
});

describe("auth callback route", () => {
  it("exchanges a valid recovery code and redirects to the sanitized reset-password path", async () => {
    mocks.exchangeCodeForSession.mockResolvedValue({ error: null });
    const request = new NextRequest(
      "http://localhost:3000/auth/callback?code=abc123&next=%2Freset-password",
    );
    const response = await GET(request);
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost:3000/reset-password");
  });

  it("redirects an expired or already-used recovery link to forgot-password, not login", async () => {
    mocks.exchangeCodeForSession.mockResolvedValue({ error: { message: "invalid code" } });
    const request = new NextRequest(
      "http://localhost:3000/auth/callback?code=stale&next=%2Freset-password",
    );
    const response = await GET(request);
    expect(response.headers.get("location")).toBe(
      "http://localhost:3000/forgot-password?error=expired",
    );
  });

  it("keeps ordinary login/invitation callback failures on the login page", async () => {
    mocks.exchangeCodeForSession.mockResolvedValue({ error: { message: "invalid code" } });
    const request = new NextRequest(
      "http://localhost:3000/auth/callback?code=stale&next=%2Fdashboard",
    );
    const response = await GET(request);
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?callback=failed");
  });

  it("blocks an open redirect via next and still exchanges the session safely", async () => {
    mocks.exchangeCodeForSession.mockResolvedValue({ error: null });
    const request = new NextRequest(
      "http://localhost:3000/auth/callback?code=abc123&next=https%3A%2F%2Fevil.example",
    );
    const response = await GET(request);
    const location = response.headers.get("location") ?? "";
    expect(location.startsWith("http://localhost:3000/")).toBe(true);
    expect(location).not.toContain("evil.example");
  });

  it("redirects to login when no code is present", async () => {
    const request = new NextRequest("http://localhost:3000/auth/callback");
    const response = await GET(request);
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?callback=failed");
    expect(mocks.exchangeCodeForSession).not.toHaveBeenCalled();
  });
});
