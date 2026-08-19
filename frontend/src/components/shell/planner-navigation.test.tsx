import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PlannerNavigation } from "@/components/shell/planner-navigation";

const navigation = vi.hoisted(() => ({ pathname: "/dashboard", pending: false }));

vi.mock("next/navigation", () => ({ usePathname: () => navigation.pathname }));
vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & {
    children: ReactNode;
    href: string;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
  useLinkStatus: () => ({ pending: navigation.pending }),
}));

describe("PlannerNavigation", () => {
  beforeEach(() => {
    navigation.pathname = "/dashboard";
    navigation.pending = false;
  });

  it("marks a nested destination active and keeps admin navigation role-aware", () => {
    navigation.pathname = "/schedules/33333333-3333-4333-8333-333333333333";
    render(<PlannerNavigation admin />);

    expect(screen.getByRole("link", { name: "Schedules" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Audit log" })).toBeInTheDocument();
  });

  it("exposes a textual pending status as well as a fixed visual indicator", () => {
    navigation.pending = true;
    render(<PlannerNavigation admin={false} />);

    const schedules = screen.getByRole("link", { name: /Schedules/ });
    expect(within(schedules).getByRole("status")).toHaveTextContent("Loading Schedules");
    expect(schedules.querySelector(".nav-pending-indicator.is-pending")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Audit log" })).not.toBeInTheDocument();
  });

  it("closes the mobile menu after the pathname changes", async () => {
    const { container, rerender } = render(<PlannerNavigation admin mobile />);
    const details = container.querySelector("details");
    expect(details).not.toBeNull();
    fireEvent.click(screen.getByText("Menu"));
    expect(details).toHaveAttribute("open");

    navigation.pathname = "/orders";
    rerender(<PlannerNavigation admin mobile />);

    await waitFor(() => expect(details).not.toHaveAttribute("open"));
  });
});
