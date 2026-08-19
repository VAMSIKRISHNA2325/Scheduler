import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";

const mocks = vi.hoisted(() => ({
  resetPasswordForEmail: vi.fn(),
}));

vi.mock("@/lib/supabase/browser", () => ({
  createClient: () => ({ auth: { resetPasswordForEmail: mocks.resetPasswordForEmail } }),
}));

beforeEach(() => {
  mocks.resetPasswordForEmail.mockReset();
  mocks.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
});

describe("ForgotPasswordForm", () => {
  it("renders an accessible email field and submit button", () => {
    render(<ForgotPasswordForm />);
    expect(screen.getByLabelText("Email address")).toBeVisible();
    expect(screen.getByRole("button", { name: "Send reset link" })).toBeVisible();
  });

  it("rejects an empty submission", async () => {
    const user = userEvent.setup();
    render(<ForgotPasswordForm />);
    await user.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your email address.");
    expect(mocks.resetPasswordForEmail).not.toHaveBeenCalled();
  });

  it("rejects a malformed email", async () => {
    const user = userEvent.setup();
    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText("Email address"), "not-an-email");
    await user.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter a valid email address.");
    expect(mocks.resetPasswordForEmail).not.toHaveBeenCalled();
  });

  it("calls resetPasswordForEmail with the reset-password callback URL and shows generic success", async () => {
    const user = userEvent.setup();
    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText("Email address"), "planner@example.com");
    await user.click(screen.getByRole("button", { name: "Send reset link" }));

    await waitFor(() => expect(mocks.resetPasswordForEmail).toHaveBeenCalledTimes(1));
    const [email, options] = mocks.resetPasswordForEmail.mock.calls[0] as [
      string,
      { redirectTo: string },
    ];
    expect(email).toBe("planner@example.com");
    expect(options.redirectTo).toContain("/auth/callback?next=");
    expect(options.redirectTo).toContain(encodeURIComponent("/reset-password"));

    expect(await screen.findByText(/If an account exists for this email/)).toBeVisible();
  });

  it("does not reveal whether the account exists when Supabase returns a non-rate-limit error", async () => {
    mocks.resetPasswordForEmail.mockResolvedValue({
      data: null,
      error: { message: "User not found", status: 400 },
    });
    const user = userEvent.setup();
    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText("Email address"), "unknown@example.com");
    await user.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(await screen.findByText(/If an account exists for this email/)).toBeVisible();
  });

  it("shows a safe rate-limit message without exposing raw Supabase details", async () => {
    mocks.resetPasswordForEmail.mockResolvedValue({
      data: null,
      error: { message: "email rate limit exceeded", status: 429 },
    });
    const user = userEvent.setup();
    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText("Email address"), "planner@example.com");
    await user.click(screen.getByRole("button", { name: "Send reset link" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Too many requests. Wait a few minutes and try again.");
    expect(alert).not.toHaveTextContent("rate limit exceeded");
  });

  it("disables the submit button while the request is in flight", async () => {
    let resolveRequest: (value: { data: object; error: null }) => void = () => {};
    mocks.resetPasswordForEmail.mockReturnValue(
      new Promise((resolve) => {
        resolveRequest = resolve;
      }),
    );
    const user = userEvent.setup();
    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText("Email address"), "planner@example.com");
    await user.click(screen.getByRole("button", { name: "Send reset link" }));

    await waitFor(() => expect(screen.getByRole("button")).toBeDisabled());
    resolveRequest({ data: {}, error: null });
    await waitFor(() =>
      expect(screen.getByText(/If an account exists for this email/)).toBeVisible(),
    );
  });
});
