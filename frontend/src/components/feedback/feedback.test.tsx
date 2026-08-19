import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FailureDescription } from "@/lib/api/failure";

import { DiagnosticPanel } from "./diagnostic-panel";
import { EmptyState } from "./empty-state";
import { FormStatus } from "./form-status";
import { PageErrorState } from "./page-error-state";

const mocks = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mocks.refresh }) }));

beforeEach(() => mocks.refresh.mockReset());

describe("shared feedback components", () => {
  it("renders a neutral empty state without an error role", () => {
    render(<EmptyState description="Create the first record." title="No records yet." />);

    expect(screen.getByText("No records yet.").parentElement).toHaveClass("empty-table");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("announces form failures and keeps code and request metadata secondary", () => {
    render(
      <FormStatus
        className="calendar-form-status"
        status={{
          code: "DUPLICATE_CODE",
          error: true,
          requestId: "request-123",
          text: "A calendar with this code already exists.",
        }}
      />,
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveClass("form-status-error", "calendar-form-status");
    expect(alert).toHaveTextContent("Code: DUPLICATE_CODE · Request ID: request-123");
  });

  it("returns no diagnostic panel for an empty list and labels warnings", () => {
    const { rerender } = render(
      <DiagnosticPanel diagnostics={[]} title="Validation warnings" variant="warning" />,
    );
    expect(screen.queryByText("Validation warnings")).not.toBeInTheDocument();

    rerender(
      <DiagnosticPanel
        diagnostics={["Order ORD-1 is late."]}
        title="Validation warnings"
        variant="warning"
      />,
    );
    expect(screen.getByText("Validation warnings").parentElement).toHaveClass("warning-panel");
  });

  it("retries a retryable page failure with router refresh", async () => {
    const user = userEvent.setup();
    const failure: FailureDescription = {
      action: "Try again.",
      code: "REQUEST_TIMEOUT",
      diagnostics: ["Order ORD-1 could not be loaded."],
      explanation: "The request took too long.",
      requestId: "request-9",
      retryable: true,
      status: 0,
      title: "Orders took too long",
    };
    render(<PageErrorState failure={failure} variant="page" />);

    expect(screen.getByRole("alert")).toHaveTextContent("Orders took too long");
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(mocks.refresh).toHaveBeenCalledOnce();
  });
});
