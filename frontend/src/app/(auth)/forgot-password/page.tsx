import Link from "next/link";
import type { Metadata } from "next";

import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";

export const metadata: Metadata = { title: "Reset your password" };

export default async function ForgotPasswordPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string }>;
}) {
  const parameters = await searchParams;
  return (
    <main className="login-page" id="main-content">
      <section className="login-context" aria-labelledby="project-title">
        <div className="brand-mark" aria-hidden="true">
          HC
        </div>
        <p className="eyebrow">Factory planning workspace · IST / UTC aware</p>
        <h1 id="project-title">Reset access to the planning desk.</h1>
        <p className="login-intro">
          Enter the email address your administrator used to create your account. If it matches an
          active account, we&apos;ll send a link to choose a new password.
        </p>
      </section>

      <section className="login-panel" aria-labelledby="forgot-password-title">
        <div>
          <p className="section-index">Access / 02</p>
          <h2 id="forgot-password-title">Forgot your password?</h2>
          <p>We never confirm whether an email address has an account.</p>
        </div>
        {parameters.error === "expired" ? (
          <div className="message message-warning" role="status">
            That reset link was invalid or has expired. Request a new one below.
          </div>
        ) : null}
        <ForgotPasswordForm />
        <p className="prototype-note">
          <Link href="/login">Return to sign in</Link>
        </p>
      </section>
    </main>
  );
}
