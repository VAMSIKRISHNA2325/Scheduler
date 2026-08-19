import { ArrowRight, CheckCircle2, Circle, FileUp, Plus, Radio, TriangleAlert } from "lucide-react";
import Link from "next/link";

import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext, getFactoryDashboard } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

const checklist = [
  ["calendars", "Create working calendars", "/master-data/calendars"],
  ["machines", "Add machines", "/master-data/machines"],
  ["workers", "Add skills and workers", "/master-data/workers"],
  ["products", "Define product routings", "/master-data/products"],
  ["orders", "Add and release orders", "/orders"],
  ["schedule_runs", "Create the first schedule", "/schedules/new"],
] as const;

export default async function DashboardPage() {
  const context = await getAppContext();
  const result = await loadPageData(() => getFactoryDashboard(context), {
    subject: "Factory dashboard",
  });
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const dashboard = result.data;
  const { counts } = dashboard;
  const setupComplete = checklist.filter(([key]) => (counts[key] ?? 0) > 0).length;

  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Factory command view</p>
          <h1>Production planning, with people in the model.</h1>
          <p>
            Configure the job shop, release immutable work, and generate schedules whose delivery,
            workload, exposure and modelled cost assumptions remain inspectable.
          </p>
        </div>
        <span className="status-badge status-ok">
          <Radio aria-hidden="true" /> Demo data · fixed Aug 2026
        </span>
      </header>

      <section className="kpi-grid" aria-label="Factory totals">
        <article className="kpi-card">
          <span>Released and draft orders</span>
          <strong>{counts.orders ?? 0}</strong>
          <small>Factory-scoped records</small>
        </article>
        <article className="kpi-card">
          <span>Machines / workers</span>
          <strong>
            {counts.machines ?? 0} / {counts.workers ?? 0}
          </strong>
          <small>Active and inactive master rows</small>
        </article>
        <article className="kpi-card">
          <span>Schedule runs</span>
          <strong>{counts.schedule_runs ?? 0}</strong>
          <small>{dashboard.latestScheduleStatus ?? "No run yet"}</small>
        </article>
        <article className="kpi-card">
          <span>Recorded disruptions</span>
          <strong>{counts.disruptions ?? 0}</strong>
          <small>Explicit shop-floor events</small>
        </article>
      </section>

      <div className="workspace-grid">
        <section className="panel" aria-labelledby="setup-title">
          <header className="panel-header">
            <div>
              <p className="page-kicker">Setup readiness</p>
              <h2 id="setup-title">
                {setupComplete} of {checklist.length} foundations present
              </h2>
            </div>
            {setupComplete === checklist.length ? (
              <CheckCircle2 aria-label="Setup complete" />
            ) : (
              <TriangleAlert aria-label="Setup incomplete" />
            )}
          </header>
          <div className="panel-body">
            <ol className="setup-list">
              {checklist.map(([key, label, href]) => {
                const complete = (counts[key] ?? 0) > 0;
                return (
                  <li key={key}>
                    <Link
                      href={href}
                      aria-label={`Open ${label}; status: ${complete ? "complete" : "not started"}`}
                    >
                      <span className="setup-item-label">
                        <span className="setup-item-icon" aria-hidden="true">
                          {complete ? <CheckCircle2 /> : <Circle />}
                        </span>
                        <span>{label}</span>
                      </span>
                      <ArrowRight className="setup-item-arrow" aria-hidden="true" />
                    </Link>
                  </li>
                );
              })}
            </ol>
          </div>
        </section>
        <aside className="panel" aria-labelledby="actions-title">
          <header className="panel-header">
            <h2 id="actions-title">Next actions</h2>
          </header>
          <div className="panel-body quick-actions">
            <Link href="/imports">
              <span className="quick-action-label">
                <span className="quick-action-icon" aria-hidden="true">
                  <FileUp />
                </span>
                <span>Import production orders</span>
              </span>
              <ArrowRight className="quick-action-arrow" aria-hidden="true" />
            </Link>
            <Link href="/schedules/new">
              <span className="quick-action-label">
                <span className="quick-action-icon" aria-hidden="true">
                  <Plus />
                </span>
                <span>Create a schedule</span>
              </span>
              <ArrowRight className="quick-action-arrow" aria-hidden="true" />
            </Link>
            <Link href="/disruptions">
              <span className="quick-action-label">
                <span className="quick-action-icon" aria-hidden="true">
                  <TriangleAlert />
                </span>
                <span>Record a disruption</span>
              </span>
              <ArrowRight className="quick-action-arrow" aria-hidden="true" />
            </Link>
          </div>
        </aside>
      </div>
    </main>
  );
}
