import type { Metadata } from "next";

import { ResetPasswordForm } from "@/components/auth/reset-password-form";

export const metadata: Metadata = { title: "Set a new password" };
// Force dynamic rendering: this page has no server-read searchParams to opt it out of
// static prerendering automatically, but it must hydrate to check the recovery session.
// A statically prerendered page bakes in a build-time CSP nonce that never matches the
// fresh per-request nonce middleware issues in src/proxy.ts, silently blocking every
// script tag and leaving the page stuck on its initial "Checking…" state forever.
export const dynamic = "force-dynamic";

export default function ResetPasswordPage() {
  return (
    <main className="login-page" id="main-content">
      <section className="login-context" aria-labelledby="project-title">
        <div className="brand-mark" aria-hidden="true">
          HC
        </div>
        <p className="eyebrow">Factory planning workspace · IST / UTC aware</p>
        <h1 id="project-title">Choose a new password.</h1>
        <p className="login-intro">
          This link works once. After you set a new password, sign in again from every device.
        </p>
      </section>

      <section className="login-panel" aria-labelledby="reset-password-title">
        <div>
          <p className="section-index">Access / 03</p>
          <h2 id="reset-password-title">Set a new password</h2>
        </div>
        <ResetPasswordForm />
      </section>
    </main>
  );
}
