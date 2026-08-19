import { KeyRound, ServerCog, ShieldCheck } from "lucide-react";

import { getAppContext } from "@/lib/app-context";
import { getPublicConfig } from "@/lib/config/public";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const context = await getAppContext();
  const config = getPublicConfig();
  const membership = context.me.memberships.find((item) => item.factoryId === context.factoryId);
  const apiOrigin = new URL(config.apiBaseUrl).origin;

  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Workspace · safe configuration</p>
          <h1>Settings and access</h1>
          <p>
            Review the active tenant, server boundary and authorization source. Secrets and complete
            database or token values are intentionally unavailable in this browser view.
          </p>
        </div>
      </header>

      <section className="kpi-grid" aria-label="Workspace configuration">
        <article className="kpi-card">
          <ShieldCheck aria-hidden="true" />
          <span>Database-backed role</span>
          <strong>{membership?.role ?? "No membership"}</strong>
          <small>{context.factory.factoryName}</small>
        </article>
        <article className="kpi-card">
          <ServerCog aria-hidden="true" />
          <span>Business API origin</span>
          <strong>{apiOrigin}</strong>
          <small>Operational data travels through FastAPI only</small>
        </article>
        <article className="kpi-card">
          <KeyRound aria-hidden="true" />
          <span>Authentication</span>
          <strong>Supabase SSR</strong>
          <small>Publishable browser configuration; bearer token sent to FastAPI</small>
        </article>
        <article className="kpi-card">
          <span>Factory timezone</span>
          <strong>{context.factory.factoryTimezone}</strong>
          <small>Default display fallback: {config.defaultTimezone}</small>
        </article>
      </section>

      <section className="panel">
        <header className="panel-header">
          <div>
            <p className="page-kicker">Security boundary</p>
            <h2>What this page will not reveal</h2>
          </div>
        </header>
        <div className="panel-body">
          <p>
            Database credentials, Supabase secret keys, access and refresh tokens, and complete
            backend configuration are server-only. Role changes and factory membership are managed
            by an administrator through trusted backend operations, never through browser state.
          </p>
        </div>
      </section>
    </main>
  );
}
