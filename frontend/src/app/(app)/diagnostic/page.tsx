import { CheckCircle2, Database, KeyRound, ServerCog } from "lucide-react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { PageErrorState } from "@/components/feedback/page-error-state";
import { apiRequest } from "@/lib/api/client";
import { loadPageData } from "@/lib/page-data";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Integration diagnostic" };
export const dynamic = "force-dynamic";

interface MeResponse {
  data: {
    accessState: string;
    memberships: unknown[];
    user: { email: string | null; id: string };
  };
  meta: { appVersion: string; requestId: string };
}

export default async function DiagnosticPage() {
  const supabase = await createClient();
  const claimsResult = await supabase.auth.getClaims();
  if (!claimsResult.data?.claims) redirect("/login");
  const sessionResult = await supabase.auth.getSession();
  const accessToken = sessionResult.data.session?.access_token;
  if (!accessToken) redirect("/login");

  const result = await loadPageData(
    () => apiRequest<MeResponse>("auth/me", { accessToken, timeoutMs: 15_000 }),
    { subject: "Authentication diagnostic" },
  );
  if (!result.ok)
    return (
      <main className="workspace" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const me = result.data;

  return (
    <main className="workspace" id="main-content">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Milestone M1 · integration proof</p>
          <h1>Authentication boundary diagnostic</h1>
          <p>
            This page proves that a cookie-backed Supabase session can present its access token to
            FastAPI. Operational factory access is added from database memberships in M2/M8.
          </p>
        </div>
        <span className="status-badge status-ok">
          <CheckCircle2 aria-hidden="true" />
          Boundary verified
        </span>
      </header>

      <section className="diagnostic-grid" aria-label="Integration components">
        <article className="diagnostic-card">
          <KeyRound aria-hidden="true" />
          <p className="section-index">01 / Identity</p>
          <h2>Supabase SSR session</h2>
          <p>Verified claims were read server-side before the bearer token was used.</p>
          <span className="inline-state">Session present</span>
        </article>
        <article className="diagnostic-card">
          <ServerCog aria-hidden="true" />
          <p className="section-index">02 / API</p>
          <h2>FastAPI token check</h2>
          <p>Authenticated subject {me.data.user.id}</p>
          <span className="inline-state">{me.data.accessState}</span>
        </article>
        <article className="diagnostic-card diagnostic-card-muted">
          <Database aria-hidden="true" />
          <p className="section-index">03 / Membership</p>
          <h2>Factory authorization</h2>
          <p>Database-backed profile and membership roles arrive in the next contract milestone.</p>
          <span className="inline-state">Pending M2/M8</span>
        </article>
      </section>

      <section className="evidence-panel" aria-labelledby="evidence-title">
        <div>
          <p className="section-index">Returned evidence</p>
          <h2 id="evidence-title">Protected request accepted</h2>
        </div>
        <dl>
          <div>
            <dt>Subject</dt>
            <dd>{me.data.user.id}</dd>
          </div>
          <div>
            <dt>Email</dt>
            <dd>{me.data.user.email ?? "Not included in token"}</dd>
          </div>
          <div>
            <dt>Backend version</dt>
            <dd>{me.meta.appVersion}</dd>
          </div>
          <div>
            <dt>Request ID</dt>
            <dd>{me.meta.requestId}</dd>
          </div>
        </dl>
      </section>
    </main>
  );
}
