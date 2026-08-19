import { Activity, CalendarClock, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";

import { LoginForm } from "@/components/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ configuration?: string; next?: string; password?: string }>;
}) {
  const parameters = await searchParams;
  return (
    <main className="login-page" id="main-content">
      <section className="login-context" aria-labelledby="project-title">
        <div className="brand-mark" aria-hidden="true">
          HC
        </div>
        <p className="eyebrow">Factory planning workspace · IST / UTC aware</p>
        <h1 id="project-title">Human-centred plans for a shop floor that keeps changing.</h1>
        <p className="login-intro">
          Build feasible machine-and-worker schedules, examine the trade-offs, and repair the plan
          when actual production diverges.
        </p>
        <ul className="capability-list" aria-label="System capabilities">
          <li>
            <CalendarClock aria-hidden="true" />
            <span>
              <strong>Schedule with constraints</strong>
              Machines, skills, shifts and due dates share one validated timeline.
            </span>
          </li>
          <li>
            <Activity aria-hidden="true" />
            <span>
              <strong>Recover deliberately</strong>
              Local repair and full rescheduling remain separate, comparable decisions.
            </span>
          </li>
          <li>
            <ShieldCheck aria-hidden="true" />
            <span>
              <strong>Keep results traceable</strong>
              Every accepted run retains its inputs, seed, solver status and provenance.
            </span>
          </li>
        </ul>
      </section>

      <section className="login-panel" aria-labelledby="sign-in-title">
        <div>
          <p className="section-index">Access / 01</p>
          <h2 id="sign-in-title">Sign in to the planning desk</h2>
          <p>Accounts are issued by a factory administrator. Public sign-up is disabled.</p>
        </div>
        {parameters.configuration === "missing" ? (
          <div className="message message-warning" role="status">
            Supabase public authentication values are not configured. Copy `.env.example` to
            `.env.local` and use values reported by the local Supabase CLI.
          </div>
        ) : null}
        {parameters.password === "updated" ? (
          <div className="message message-success" role="status">
            Your password has been updated. Sign in with your new password.
          </div>
        ) : null}
        <LoginForm returnPath={parameters.next} />
        <p className="prototype-note">
          Academic decision-support prototype. Schedules require planner review before use.
        </p>
      </section>
    </main>
  );
}
