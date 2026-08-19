import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

const mocks = vi.hoisted(() => ({ getAppContext: vi.fn(), refresh: vi.fn() }));

vi.mock("@/lib/app-context", () => ({ getAppContext: mocks.getAppContext }));
vi.mock("@/components/shell/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="app-shell">{children}</div>
  ),
}));
vi.mock("next/navigation", async (importOriginal) => {
  const actual = await importOriginal<typeof import("next/navigation")>();
  return { ...actual, useRouter: () => ({ refresh: mocks.refresh }) };
});

import AppLayout from "./layout";

beforeEach(() => {
  mocks.getAppContext.mockReset();
  mocks.refresh.mockReset();
});

describe("authenticated application layout", () => {
  it("shows an inline explained failure and sign-out escape when context loading fails", async () => {
    mocks.getAppContext.mockRejectedValue(
      new ApiError("DEPENDENCY_UNAVAILABLE", "Database unavailable.", 503, "request-layout"),
    );

    render(await AppLayout({ children: <p>Protected page</p> }));

    expect(screen.getByRole("alert")).toHaveTextContent("temporarily unavailable");
    expect(screen.getByRole("button", { name: "Sign out" })).toBeVisible();
    expect(screen.queryByTestId("app-shell")).not.toBeInTheDocument();
  });

  it("renders the application shell after context loads", async () => {
    mocks.getAppContext.mockResolvedValue({ factoryId: "factory-1" });

    render(await AppLayout({ children: <p>Protected page</p> }));

    expect(screen.getByTestId("app-shell")).toHaveTextContent("Protected page");
  });
});
