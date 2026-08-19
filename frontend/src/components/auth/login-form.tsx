"use client";

import { Eye, EyeOff, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { sanitizeReturnPath } from "@/lib/auth/return-path";
import { createClient } from "@/lib/supabase/browser";

interface LoginValues {
  email: string;
  password: string;
}

export function LoginForm({ returnPath }: { returnPath?: string }) {
  const router = useRouter();
  const [showPassword, setShowPassword] = useState(false);
  const [serviceError, setServiceError] = useState<string | null>(null);
  const {
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
  } = useForm<LoginValues>({ defaultValues: { email: "", password: "" } });

  const submit = handleSubmit(async (values) => {
    setServiceError(null);
    try {
      const supabase = createClient();
      const { error } = await supabase.auth.signInWithPassword(values);
      if (error) {
        setServiceError("Sign-in failed. Check your credentials or contact an administrator.");
        return;
      }
      router.replace(sanitizeReturnPath(returnPath));
      router.refresh();
    } catch {
      setServiceError("Authentication is unavailable. Verify the local or hosted Supabase setup.");
    }
  });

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

      <div className="field-group">
        <div className="field-group-heading">
          <label htmlFor="password">Password</label>
          <Link href="/forgot-password">Forgot password?</Link>
        </div>
        <div className="password-field">
          <input
            id="password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={errors.password ? "password-error" : undefined}
            {...register("password", { required: "Enter your password." })}
          />
          <button
            className="icon-button"
            type="button"
            aria-label={showPassword ? "Hide password" : "Show password"}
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
        ) : null}
      </div>

      {serviceError ? (
        <div className="message message-error" role="alert">
          {serviceError}
        </div>
      ) : null}

      <button className="primary-button" type="submit" disabled={isSubmitting}>
        {isSubmitting ? <LoaderCircle className="spin" aria-hidden="true" /> : null}
        {isSubmitting ? "Signing in…" : "Enter planning workspace"}
      </button>
    </form>
  );
}
