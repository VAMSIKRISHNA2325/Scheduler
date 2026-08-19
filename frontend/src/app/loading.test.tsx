import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ pathname: "/dashboard" }));

vi.mock("next/navigation", () => ({ usePathname: () => mocks.pathname }));

import RootLoading from "./loading";

beforeEach(() => {
  mocks.pathname = "/dashboard";
});

describe("root loading boundary", () => {
  it("preserves the authenticated shell and dashboard geometry after sign in", () => {
    render(<RootLoading />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading factory dashboard");
    expect(document.querySelector('[data-skeleton-region="authenticated-bootstrap"]')).toHaveClass(
      "planner-shell",
    );
    expect(document.querySelector('[data-skeleton-region="bootstrap-sidebar"]')).toHaveClass(
      "sidebar",
    );
    expect(document.querySelector('[data-skeleton-region="bootstrap-topbar"]')).toHaveClass(
      "planner-topbar",
    );
    expect(document.querySelectorAll('[data-skeleton-region="kpis"] > article')).toHaveLength(4);
    expect(document.querySelector('[data-skeleton-region="dashboard-workspace"]')).toBeVisible();
    expect(document.querySelectorAll(".loading-block, .loading-line")).toHaveLength(0);
  });

  it("preserves the two-panel authentication layout on public account routes", () => {
    mocks.pathname = "/login";
    render(<RootLoading />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading secure sign in");
    expect(document.querySelector("main.login-page")).toHaveAttribute("aria-busy", "true");
    expect(document.querySelector(".skeleton-login-context")).toBeVisible();
    expect(document.querySelector(".skeleton-login-panel")).toBeVisible();
    expect(document.querySelector(".planner-shell")).not.toBeInTheDocument();
  });
});
