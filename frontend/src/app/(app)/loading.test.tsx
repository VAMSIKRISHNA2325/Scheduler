import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import AuditLoading from "@/app/(app)/audit/loading";
import CalendarRouteLoading from "@/app/(app)/master-data/calendars/loading";
import AppLoading from "@/app/(app)/loading";
import ProductsLoading from "@/app/(app)/master-data/products/loading";
import RecoveryRouteLoading from "@/app/(app)/schedules/[runId]/disrupt/loading";
import ScheduleDetailRouteLoading from "@/app/(app)/schedules/[runId]/loading";
import DashboardRouteLoading from "@/app/(app)/dashboard/loading";
import ExperimentsLoading from "@/app/(app)/experiments/loading";
import ImportRouteLoading from "@/app/(app)/imports/loading";
import ScheduleListRouteLoading from "@/app/(app)/schedules/loading";
import ScheduleWizardRouteLoading from "@/app/(app)/schedules/new/loading";

describe("authenticated route loading fallback", () => {
  it("keeps the main landmark and announces a bounded generic fallback", () => {
    render(<AppLoading />);

    expect(screen.getByRole("main")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("status")).toHaveTextContent("Loading planning workspace");
    expect(document.querySelector(".skeleton-safety-panel")).toBeInTheDocument();
    expect(document.querySelectorAll(".loading-block")).toHaveLength(0);
  });

  it("mirrors the recovery heading, five-step strip, clock, counts, panel, and actions", () => {
    render(<RecoveryRouteLoading />);

    expect(screen.getByRole("main")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("status")).toHaveTextContent("Loading disruption recovery");
    expect(document.querySelectorAll(".planner-page-heading")).toHaveLength(1);
    expect(document.querySelectorAll(".recovery-progress > li")).toHaveLength(5);
    expect(document.querySelectorAll(".recovery-panel")).toHaveLength(1);
    expect(document.querySelectorAll('[data-skeleton-region="clock-controls"] > *')).toHaveLength(
      3,
    );
    expect(document.querySelectorAll('[data-skeleton-region="clock-evidence"] > *')).toHaveLength(
      3,
    );
    expect(
      document.querySelectorAll('[data-skeleton-region="state-counts"] > article'),
    ).toHaveLength(3);
    expect(document.querySelectorAll(".wizard-actions .skeleton-button")).toHaveLength(2);
  });

  it("keeps dashboard KPI and asymmetric workspace placement", () => {
    render(<DashboardRouteLoading />);

    expect(document.querySelectorAll('[data-skeleton-region="kpis"] > article')).toHaveLength(4);
    const workspace = document.querySelector('[data-skeleton-region="dashboard-workspace"]');
    expect(workspace).not.toBeNull();
    expect(workspace?.children).toHaveLength(2);
    expect(workspace?.children[0]).toHaveClass("skeleton-dashboard-readiness");
    expect(workspace?.children[1]).toHaveClass("skeleton-dashboard-actions");
  });

  it("preserves product form-first and calendar create-record-override order", () => {
    const { rerender } = render(<ProductsLoading />);
    let layout = document.querySelector('[data-skeleton-region="data-layout"]');
    expect(layout?.children[0]).toHaveAttribute("data-skeleton-region", "form");
    expect(layout?.children[1]).toHaveAttribute("data-skeleton-region", "table");

    rerender(<CalendarRouteLoading />);
    layout = document.querySelector('[data-skeleton-region="calendar-workflow"]');
    expect(layout?.children).toHaveLength(3);
    expect(layout?.children[0]).toHaveAttribute("data-skeleton-region", "form");
    expect(layout?.children[1]).toHaveAttribute("data-skeleton-region", "table");
    expect(layout?.children[2]).toHaveAttribute("data-skeleton-region", "form");
  });

  it.each([
    ["audit", AuditLoading, "Loading audit log"],
    ["imports", ImportRouteLoading, "Loading import centre"],
    ["schedule list", ScheduleListRouteLoading, "Loading schedule runs"],
    ["schedule wizard", ScheduleWizardRouteLoading, "Loading schedule studio"],
    ["schedule detail", ScheduleDetailRouteLoading, "Loading schedule evidence"],
    ["experiments", ExperimentsLoading, "Loading interactive experiments"],
  ])("provides an accessible nearest loading boundary for %s", (_name, Loading, status) => {
    render(<Loading />);

    const main = screen.getByRole("main");
    expect(main).toHaveAttribute("aria-busy", "true");
    expect(within(main).getByRole("status")).toHaveTextContent(status);
    expect(main.querySelector(".skeleton-content")).toHaveAttribute("aria-hidden", "true");
  });
});
