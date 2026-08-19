"use client";

import { Eye, EyeOff, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";

import { PASSWORD_POLICY_HINT, passwordPolicyError } from "@/lib/auth/password-policy";
import { createClient } from "@/lib/supabase/browser";

interface ResetPasswordValues {
  confirmPassword: string;
  password: string;
}

type SessionState = "checking" | "invalid" | "valid";

const UPDATE_FAILED_MESSAGE =
  "Could not update your password. Request a new reset link and try again.";
const UNAVAILABLE_MESSAGE = "Password reset is unavailable right now. Try again shortly.";
const SESSION_CHECK_TIMEOUT_MS = 8_000;

export function ResetPasswordForm() {
  const router = useRouter();
  const [sessionState, setSessionState] = useState<SessionState>("checking");
  const [showPassword, setShowPassword] = useState(false);
  const [serviceError, setServiceError] = useState<string | null>(null);
  const {
    formState: { errors, isSubmitting },
    getValues,
    handleSubmit,
    register,
    reset,
  } = useForm<ResetPasswordValues>({ defaultValues: { confirmPassword: "", password: "" } });

  useEffect(() => {
    let active = true;
    const supabase = createClient();
    // Fail closed to "invalid" rather than hanging on "Checking…" forever if Supabase
    // Auth is slow or unreachable.
    let timeoutId: ReturnType<typeof setTimeout>;
    const timeout = new Promise<"timeout">((resolve) => {
      timeoutId = setTimeout(() => resolve("timeout"), SESSION_CHECK_TIMEOUT_MS);
    });
    Promise.race([supabase.auth.getUser(), timeout])
      .then((result) => {
        if (!active) return;
        const valid = result !== "timeout" && !result.error && Boolean(result.data.user);
        setSessionState(valid ? "valid" : "invalid");
      })
      .catch(() => {
        if (active) setSessionState("invalid");
      })
      .finally(() => clearTimeout(timeoutId));
    return () => {
      active = false;
      clearTimeout(timeoutId);
    };
  }, []);

  const submit = handleSubmit(async (values) => {
    setServiceError(null);
    try {
      const supabase = createClient();
      const { error } = await supabase.auth.updateUser({ password: values.password });
      reset({ confirmPassword: "", password: "" });
      if (error) {
        setServiceError(UPDATE_FAILED_MESSAGE);
        return;
      }
      await supabase.auth.signOut({ scope: "global" });
      router.replace("/login?password=updated");
    } catch {
      reset({ confirmPassword: "", password: "" });
      setServiceError(UNAVAILABLE_MESSAGE);
    }
  });

  if (sessionState === "checking") {
    return (
      <p className="message message-warning" role="status">
        <LoaderCircle className="spin" aria-hidden="true" /> Checking your reset link…
      </p>
    );
  }

  if (sessionState === "invalid") {
    return (
      <div className="message message-error" role="alert">
        <p>This password-reset link is invalid or has expired.</p>
        <p>
          <Link href="/forgot-password">Request a new reset link</Link>
        </p>
      </div>
    );
  }

  return (
    <form className="login-form" onSubmit={submit} noValidate>
      <div className="field-group">
        <label htmlFor="password">New password</label>
        <div className="password-field">
          <input
            id="password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={errors.password ? "password-error" : "password-help"}
            {...register("password", {
              required: "Enter a new password.",
              validate: (value) => passwordPolicyError(value) ?? true,
            })}
          />
          <button
            className="icon-button"
            type="button"
            aria-label={showPassword ? "Hide passwords" : "Show passwords"}
            aria-pressed={showPassword}
            onClick={() => setShowPassword((visible) => !visible)}
          >
            {showPassword ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
          </button>
        </div>
        {errors.password ? (
          <p className="field-error" id="password-error" role="alert">
            {errors.password.message}
          </p>
        ) : (
          <p className="field-help" id="password-help">
            {PASSWORD_POLICY_HINT}
          </p>
        )}
      </div>

      <div className="field-group">
        <label htmlFor="confirmPassword">Confirm new password</label>
        <input
          id="confirmPassword"
          type={showPassword ? "text" : "password"}
          autoComplete="new-password"
          aria-invalid={Boolean(errors.confirmPassword)}
          aria-describedby={errors.confirmPassword ? "confirm-password-error" : undefined}
          {...register("confirmPassword", {
            required: "Confirm your new password.",
            validate: (value) => value === getValues("password") || "Passwords do not match.",
          })}
        />
        {errors.confirmPassword ? (
          <p className="field-error" id="confirm-password-error" role="alert">
            {errors.confirmPassword.message}
          </p>
        ) : null}
      </div>

      {serviceError ? (
        <div className="message message-error" role="alert">
          {serviceError}
        </div>
      ) : null}

      <button className="primary-button" type="submit" disabled={isSubmitting}>
        {isSubmitting ? <LoaderCircle className="spin" aria-hidden="true" /> : null}
        {isSubmitting ? "Updating…" : "Set new password"}
      </button>
    </form>
  );
}
