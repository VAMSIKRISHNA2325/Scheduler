import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ImportCentre } from "@/components/imports/import-centre";
import { CalendarForm } from "@/components/master-data/calendar-form";
import { MachineForm } from "@/components/master-data/machine-form";
import { ProductForm } from "@/components/master-data/product-form";
import { SkillForm } from "@/components/master-data/skill-form";
import { WorkerForm } from "@/components/master-data/worker-form";
import { OrderForm } from "@/components/orders/order-form";
import { ApiError } from "@/lib/api/errors";
import type { ResourceItem } from "@/lib/app-context";

const mocks = vi.hoisted(() => ({
  apiDownload: vi.fn(),
  apiRequest: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mocks.refresh }) }));
vi.mock("@/lib/api/session-client", () => ({
  apiDownloadWithSession: mocks.apiDownload,
  apiRequestWithSession: mocks.apiRequest,
}));

const calendar: ResourceItem = {
  active: true,
  attributes: { timezone: "Asia/Kolkata", weekly_pattern: {} },
  code: "DAY SHIFT",
  id: "11111111-1111-4111-8111-111111111111",
  name: "Day shift",
};
const machine: ResourceItem = {
  active: true,
  attributes: {},
  code: "MC-01",
  id: "22222222-2222-4222-8222-222222222222",
  name: "Mill 01",
};
const skill: ResourceItem = {
  active: true,
  attributes: {},
  code: "MILL",
  id: "33333333-3333-4333-8333-333333333333",
  name: "Milling",
};
const product: ResourceItem = {
  active: true,
  attributes: { route_version: 1 },
  code: "PART-A",
  id: "44444444-4444-4444-8444-444444444444",
  name: "Part A",
};

beforeEach(() => {
  mocks.apiDownload.mockReset();
  mocks.apiRequest.mockReset();
  mocks.refresh.mockReset();
});

describe("master data, orders, and import forms", () => {
  it("supports a keyboard-only labelled skill creation and maps duplicate conflicts", async () => {
    const user = userEvent.setup();
    mocks.apiRequest.mockResolvedValueOnce({ data: { id: skill.id } });
    render(<SkillForm canEdit factoryId="factory-1" />);

    await user.tab();
    expect(screen.getByLabelText("Code")).toHaveFocus();
    await user.keyboard("mill-2");
    await user.tab();
    expect(screen.getByLabelText("Name")).toHaveFocus();
    await user.keyboard("Milling two");
    await user.click(screen.getByRole("button", { name: "Create skill" }));

    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledTimes(1));
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "factories/factory-1/skills",
      expect.objectContaining({ body: expect.objectContaining({ code: "MILL-2" }) }),
    );

    mocks.apiRequest.mockRejectedValueOnce(
      new ApiError("DUPLICATE_CODE", "duplicate", 409, "request-id"),
    );
    await user.type(screen.getByLabelText("Code"), "MILL-2");
    await user.type(screen.getByLabelText("Name"), "Milling two");
    await user.click(screen.getByRole("button", { name: "Create skill" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
  });

  it("renders labels and inline validation for every principal setup form", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<CalendarForm canEdit factoryId="factory-1" />);
    expect(screen.getByText("Weekly preview")).toBeVisible();
    await user.clear(screen.getByLabelText("Name"));
    await user.click(screen.getByRole("button", { name: "Create calendar" }));
    expect(await screen.findByText("Enter a calendar name.")).toBeVisible();

    rerender(<MachineForm calendars={[calendar]} canEdit factoryId="factory-1" />);
    expect(screen.getByLabelText("Machine code")).toBeVisible();
    expect(screen.getByLabelText("Calendar")).toBeVisible();

    rerender(<WorkerForm calendars={[calendar]} canEdit factoryId="factory-1" skills={[skill]} />);
    expect(screen.getByLabelText("Worker code")).toBeVisible();
    expect(screen.getByLabelText("Milling level")).toBeDisabled();

    rerender(<ProductForm factoryId="factory-1" machines={[machine]} skills={[skill]} />);
    expect(screen.getByLabelText("Product code")).toBeVisible();
    expect(screen.getByLabelText("Machine option")).toBeVisible();
    expect(screen.getByLabelText("Required skill")).toBeVisible();
    expect(screen.getByText("1 operation")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Add operation" }));
    expect(screen.getByText("2 operations")).toBeVisible();
    expect(screen.getAllByRole("heading", { name: /^Operation \d+$/ })).toHaveLength(2);

    rerender(<OrderForm factoryId="factory-1" products={[product]} />);
    expect(screen.getByLabelText("Order code")).toBeVisible();
    expect(screen.getByLabelText("Product / current route")).toBeVisible();
    expect(screen.getByLabelText("Due")).toBeVisible();
  });

  it("announces calendar API failures with error styling and structured metadata", async () => {
    const user = userEvent.setup();
    mocks.apiRequest.mockRejectedValueOnce(
      new ApiError("DUPLICATE_CODE", "Duplicate calendar.", 409, "request-calendar"),
    );
    render(<CalendarForm canEdit factoryId="factory-1" />);

    await user.type(screen.getByLabelText("Name"), "Main shift");
    await user.click(screen.getByRole("button", { name: "Create calendar" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveClass("form-status-error", "calendar-form-status");
    expect(alert).toHaveTextContent("already exists");
    expect(alert).toHaveTextContent("Request ID: request-calendar");
  });

  it("blocks an invalid CSV from committing any rows and exposes its row error", async () => {
    const user = userEvent.setup();
    mocks.apiRequest.mockResolvedValueOnce({
      data: {
        errorRows: 1,
        errors: [{ code: "REQUIRED", column: "name", message: "Name is required.", row: 2 }],
        importToken: "55555555-5555-4555-8555-555555555555",
        importType: "skills",
        rows: 1,
        valid: false,
        validRows: 0,
      },
    });
    const { container } = render(<ImportCentre factoryId="factory-1" />);
    const input = container.querySelector('input[type="file"]');
    if (!(input instanceof HTMLInputElement)) throw new Error("File input was not rendered.");
    const file = new File(["code,name\r\nBROKEN,"], "skills.csv", { type: "text/csv" });
    Object.defineProperty(file, "text", { value: async () => "code,name\r\nBROKEN," });

    await user.selectOptions(screen.getByLabelText("Data type"), "skills");
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: "Validate file" }));

    expect(await screen.findByText("Name is required.")).toBeVisible();
    expect(screen.getByText("Blocked")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Commit all valid rows" })).not.toBeInTheDocument();
    expect(mocks.apiRequest).toHaveBeenCalledTimes(1);
  });
});
