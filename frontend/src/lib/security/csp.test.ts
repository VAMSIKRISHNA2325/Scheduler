import { describe, expect, it } from "vitest";

import { buildContentSecurityPolicy } from "./csp";

describe("content security policy", () => {
  it("uses a nonce and exact API/Auth origins without production script exceptions", () => {
    const policy = buildContentSecurityPolicy({
      apiBaseUrl: "https://api.scheduler.example/api/v1",
      nonce: "fixed-test-nonce",
      supabaseUrl: "https://project.supabase.co",
    });

    expect(policy).toContain("script-src 'self' 'nonce-fixed-test-nonce' 'strict-dynamic'");
    expect(policy).toContain(
      "connect-src 'self' https://api.scheduler.example https://project.supabase.co wss://project.supabase.co",
    );
    expect(policy).toContain("object-src 'none'");
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).not.toContain("'unsafe-eval'");
    expect(policy).not.toMatch(/script-src[^;]*'unsafe-inline'/);
  });
});
