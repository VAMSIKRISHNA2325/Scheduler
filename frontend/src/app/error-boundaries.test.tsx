import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ErrorPage from "./error";
import NotFound from "./not-found";

afterEach(() => vi.restoreAllMocks());

describe("last-resort route boundaries", () => {
  it("shows only the safe Next error digest and an honest retry", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(
      <ErrorPage
        error={Object.assign(new Error("private server exception"), { digest: "digest-123" })}
        reset={vi.fn()}
      />,
    );

    expect(screen.getByText("Error reference: digest-123")).toBeVisible();
    expect(screen.queryByText("private server exception")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeVisible();
  });

  it("returns missing records to the dashboard instead of the debug diagnostic", () => {
    render(<NotFound />);

    expect(screen.getByRole("link", { name: "Return to workspace" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
  });
});
