import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/(auth)/login/page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), replace: vi.fn() }) }));
vi.mock("@/lib/supabase/browser", () => ({
  createClient: () => ({ auth: { signInWithPassword: vi.fn() } }),
}));

describe("LoginPage", () => {
  it("shows the password-updated message only for the exact approved query state", async () => {
    const element = await LoginPage({ searchParams: Promise.resolve({ password: "updated" }) });
    render(element);
    expect(
      screen.getByText("Your password has been updated. Sign in with your new password."),
    ).toBeVisible();
  });

  it("does not show the password-updated message for other values", async () => {
    const element = await LoginPage({
      searchParams: Promise.resolve({ password: "<script>alert(1)</script>" }),
    });
    render(element);
    expect(screen.queryByText(/Your password has been updated/)).not.toBeInTheDocument();
    expect(screen.queryByText(/script/)).not.toBeInTheDocument();
  });

  it("omits the message when no password query parameter is present", async () => {
    const element = await LoginPage({ searchParams: Promise.resolve({}) });
    render(element);
    expect(screen.queryByText(/Your password has been updated/)).not.toBeInTheDocument();
  });
});
