import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ResetPasswordForm } from "@/components/auth/reset-password-form";

const mocks = vi.hoisted(() => ({
  getUser: vi.fn(),
  replace: vi.fn(),
  signOut: vi.fn(),
  updateUser: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: mocks.replace }) }));
vi.mock("@/lib/supabase/browser", () => ({
  createClient: () => ({
    auth: {
      getUser: mocks.getUser,
      signOut: mocks.signOut,
      updateUser: mocks.updateUser,
    },
  }),
}));

const validSession = { data: { user: { id: "user-1" } }, error: null };

async function fillAndSubmit(
  user: ReturnType<typeof userEvent.setup>,
  password: string,
  confirmPassword: string,
) {
  await user.type(screen.getByLabelText("New password"), password);
  await user.type(screen.getByLabelText("Confirm new password"), confirmPassword);
  await user.click(screen.getByRole("button", { name: "Set new password" }));
}

beforeEach(() => {
  mocks.getUser.mockReset();
  mocks.replace.mockReset();
  mocks.signOut.mockReset();
  mocks.updateUser.mockReset();
  mocks.signOut.mockResolvedValue({ error: null });
  mocks.updateUser.mockResolvedValue({ data: {}, error: null });
});

describe("ResetPasswordForm", () => {
  it("shows an invalid-link message when there is no recovery session", async () => {
    mocks.getUser.mockResolvedValue({ data: { user: null }, error: { message: "no session" } });
    render(<ResetPasswordForm />);
    expect(
      await screen.findByText("This password-reset link is invalid or has expired."),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Request a new reset link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  it("shows the form once a valid recovery session is confirmed via getUser", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    render(<ResetPasswordForm />);
    expect(await screen.findByLabelText("New password")).toBeVisible();
    expect(screen.getByLabelText("Confirm new password")).toBeVisible();
  });

  it("rejects a password shorter than 8 characters", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "Ab1", "Ab1");
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 8 characters");
    expect(mocks.updateUser).not.toHaveBeenCalled();
  });

  it("requires a lowercase letter", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "PASSWORD1", "PASSWORD1");
    expect(await screen.findByRole("alert")).toHaveTextContent("lowercase letter");
  });

  it("requires an uppercase letter", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "password1", "password1");
    expect(await screen.findByRole("alert")).toHaveTextContent("uppercase letter");
  });

  it("requires a digit", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "PasswordOnly", "PasswordOnly");
    expect(await screen.findByRole("alert")).toHaveTextContent("one number");
  });

  it("rejects a mismatched confirmation", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "GoodPass1", "GoodPass2");
    expect(await screen.findByRole("alert")).toHaveTextContent("Passwords do not match.");
    expect(mocks.updateUser).not.toHaveBeenCalled();
  });

  it("updates the password, signs out globally, and redirects to the updated login state", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "GoodPass1", "GoodPass1");

    await waitFor(() => expect(mocks.updateUser).toHaveBeenCalledWith({ password: "GoodPass1" }));
    await waitFor(() => expect(mocks.signOut).toHaveBeenCalledWith({ scope: "global" }));
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/login?password=updated"));
  });

  it("shows a safe message without raw Supabase details when updateUser fails", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    mocks.updateUser.mockResolvedValue({
      data: null,
      error: { message: "Password should contain at least one symbol", status: 422 },
    });
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "GoodPass1", "GoodPass1");

    const alert = await screen.findByText(
      "Could not update your password. Request a new reset link and try again.",
    );
    expect(alert).toBeVisible();
    expect(screen.queryByText(/symbol/)).not.toBeInTheDocument();
    expect(mocks.signOut).not.toHaveBeenCalled();
    expect(mocks.replace).not.toHaveBeenCalled();
  });

  it("clears the password fields after submission", async () => {
    mocks.getUser.mockResolvedValue(validSession);
    const user = userEvent.setup();
    render(<ResetPasswordForm />);
    await screen.findByLabelText("New password");
    await fillAndSubmit(user, "GoodPass1", "GoodPass1");

    await waitFor(() => expect(mocks.updateUser).toHaveBeenCalled());
    await waitFor(() =>
      expect(screen.getByLabelText<HTMLInputElement>("New password").value).toBe(""),
    );
  });
});
