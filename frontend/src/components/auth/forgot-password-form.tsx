"use client";

import { LoaderCircle } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { createClient } from "@/lib/supabase/browser";

const GENERIC_SUCCESS_MESSAGE =
  "If an account exists for this email, a password-reset link has been sent. Check your inbox " +
  "and spam folder.";
const RATE_LIMIT_MESSAGE = "Too many requests. Wait a few minutes and try again.";
const UNAVAILABLE_MESSAGE = "Password reset is unavailable right now. Try again shortly.";

interface ForgotPasswordValues {
  email: string;
}

export function ForgotPasswordForm() {
  const [status, setStatus] = useState<"idle" | "success" | "rate-limited" | "unavailable">("idle");
  const {
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
  } = useForm<ForgotPasswordValues>({ defaultValues: { email: "" } });

  const submit = handleSubmit(async (values) => {
    setStatus("idle");
    try {
      const supabase = createClient();
      const { error } = await supabase.auth.resetPasswordForEmail(values.email, {
        redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(
          "/reset-password",
        )}`,
      });
      if (error && error.status === 429) {
        setStatus("rate-limited");
        return;
      }
      // Any other outcome, including "no account with this email", shows the same
      // generic success response so the form never reveals account existence.
      setStatus("success");
    } catch {
      setStatus("unavailable");
    }
  });

  if (status === "success") {
    return (
      <div className="message message-success" role="status">
        {GENERIC_SUCCESS_MESSAGE}
      </div>
    );
  }

  return (
    <form className="login-form" onSubmit={submit} noValidate>
      <div className="field-group">
        <label htmlFor="email">Email address</label>
        <input
          id="email"
          type="email"
          autoComplete="email"
          aria-invalid={Boolean(errors.email)}
          aria-describedby={errors.email ? "email-error" : undefined}
          {...register("email", {
            required: "Enter your email address.",
            pattern: { value: /^\S+@\S+\.\S+$/, message: "Enter a valid email address." },
          })}
        />
        {errors.email ? (
          <p className="field-error" id="email-error" role="alert">
            {errors.email.message}
          </p>
        ) : null}
      </div>

      {status === "rate-limited" ? (
        <div className="message message-warning" role="alert">
          {RATE_LIMIT_MESSAGE}
        </div>
      ) : null}
      {status === "unavailable" ? (
        <div className="message message-error" role="alert">
          {UNAVAILABLE_MESSAGE}
        </div>
      ) : null}

      <button className="primary-button" type="submit" disabled={isSubmitting}>
        {isSubmitting ? <LoaderCircle className="spin" aria-hidden="true" /> : null}
        {isSubmitting ? "Sending…" : "Send reset link"}
      </button>
    </form>
  );
}
