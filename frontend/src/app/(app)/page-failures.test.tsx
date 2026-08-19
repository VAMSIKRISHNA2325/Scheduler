import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  getAppContext: vi.fn(),
  getFactoryDashboard: vi.fn(),
  getFactoryResources: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("@/lib/api/client", () => ({ apiRequest: mocks.apiRequest }));
vi.mock("@/lib/app-context", () => ({
  getAppContext: mocks.getAppContext,
  getFactoryDashboard: mocks.getFactoryDashboard,
  getFactoryResources: mocks.getFactoryResources,
}));
vi.mock("next/navigation", async (importOriginal) => {
  const actual = await importOriginal<typeof import("next/navigation")>();
  return { ...actual, useRouter: () => ({ refresh: mocks.refresh }) };
});
vi.mock("@/components/master-data/calendar-form", () => ({
  CalendarForm: () => <div>Calendar creator</div>,
}));
vi.mock("@/components/master-data/calendar-exception-manager", () => ({
  CalendarExceptionManager: () => <div>Calendar overrides manager</div>,
}));
vi.mock("@/components/master-data/resource-table", () => ({
  ActiveState: () => <span>Active</span>,
  ResourceTable: () => <div>Resource records</div>,
}));
vi.mock("@/components/orders/order-form", () => ({ OrderForm: () => <div>Order form</div> }));

import CalendarsPage from "./master-data/calendars/page";
import AuditPage from "./audit/page";
import DisruptionsPage from "./disruptions/page";
import OrderDetailPage from "./orders/[orderId]/page";
import OrdersPage from "./orders/page";

const context = {
  accessToken: "token",
  factory: { factoryName: "Factory", factoryTimezone: "Asia/Kolkata" },
  factoryId: "factory-1",
  me: { memberships: [{ factoryId: "factory-1", role: "ADMIN" }] },
};

beforeEach(() => {
  mocks.apiRequest.mockReset();
  mocks.getAppContext.mockReset().mockResolvedValue(context);
  mocks.getFactoryDashboard.mockReset();
  mocks.getFactoryResources.mockReset();
  mocks.refresh.mockReset();
});

describe("authenticated page data failures", () => {
  it("explains a resource-list failure inside the orders page", async () => {
    mocks.getFactoryResources.mockRejectedValue(
      new ApiError("NETWORK_REQUEST_FAILED", "Could not connect.", 0, "request-orders"),
    );

    render(await OrdersPage());

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Production orders could not reach the scheduling service");
    expect(alert).toHaveTextContent("Request ID: request-orders");
  });

  it("keeps calendar records visible when only override loading fails", async () => {
    mocks.getFactoryResources.mockResolvedValue([
      { active: true, attributes: {}, code: "CAL-1", id: "calendar-1", name: "Main shift" },
    ]);
    mocks.apiRequest.mockRejectedValue(
      new ApiError("DEPENDENCY_UNAVAILABLE", "Database unavailable.", 503, "request-overrides"),
    );

    render(await CalendarsPage());

    expect(screen.getByRole("heading", { name: "Resource calendars" })).toBeVisible();
    expect(screen.getByText("Resource records")).toBeVisible();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Calendar overrides is temporarily unavailable",
    );
    expect(screen.queryByText("Calendar overrides manager")).not.toBeInTheDocument();
  });

  it("preserves the route not-found boundary for a missing order detail", async () => {
    mocks.apiRequest.mockRejectedValue(new ApiError("NOT_FOUND", "Missing.", 404));

    await expect(
      OrderDetailPage({ params: Promise.resolve({ orderId: "missing-order" }) }),
    ).rejects.toMatchObject({ digest: expect.stringContaining("NEXT_HTTP_ERROR_FALLBACK;404") });
  });

  it("replaces empty audit and disruption tables instead of leaving header rows", async () => {
    mocks.apiRequest.mockResolvedValueOnce({ data: [], meta: {} });
    const { unmount } = render(await AuditPage());

    expect(screen.getByText("No auditable factory actions have been recorded yet.")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    unmount();

    mocks.apiRequest.mockResolvedValueOnce({ data: [] });
    render(await DisruptionsPage());
    expect(screen.getByText("No feasible schedules.")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
