import type { CSSProperties, ReactNode } from "react";

function Surface({ className = "" }: { className?: string }) {
  return <span className={`skeleton-surface ${className}`.trim()} />;
}

function LoadingFrame({
  children,
  className = "",
  label,
}: {
  children: ReactNode;
  className?: string;
  label: string;
}) {
  return (
    <main
      className={`planner-page route-skeleton ${className}`.trim()}
      id="main-content"
      aria-busy="true"
    >
      <div className="skeleton-content" aria-hidden="true">
        {children}
      </div>
      <span className="sr-only" role="status">
        {label}
      </span>
    </main>
  );
}

function Heading({ actions = 0, badge = true }: { actions?: number; badge?: boolean }) {
  return (
    <header className="planner-page-heading skeleton-heading">
      <div className="skeleton-heading-copy">
        <Surface className="skeleton-kicker" />
        <Surface className="skeleton-title" />
        <Surface className="skeleton-description" />
      </div>
      {actions ? (
        <div className="heading-actions skeleton-heading-actions">
          {Array.from({ length: actions }, (_, index) => (
            <Surface className="skeleton-button" key={index} />
          ))}
        </div>
      ) : badge ? (
        <Surface className="skeleton-chip" />
      ) : null}
    </header>
  );
}

function KpiStrip({ count = 4, compact = false }: { compact?: boolean; count?: number }) {
  return (
    <section
      className={`kpi-grid skeleton-kpis ${compact ? "schedule-kpis" : ""}`.trim()}
      data-skeleton-region="kpis"
    >
      {Array.from({ length: count }, (_, index) => (
        <article className="kpi-card" key={index}>
          <Surface className="skeleton-label" />
          <Surface className="skeleton-value" />
          <Surface className="skeleton-meta" />
        </article>
      ))}
    </section>
  );
}

function PanelHeader({ action = false }: { action?: boolean }) {
  return (
    <header className="panel-header skeleton-panel-header">
      <div>
        <Surface className="skeleton-kicker" />
        <Surface className="skeleton-subtitle" />
      </div>
      {action ? <Surface className="skeleton-button skeleton-button-small" /> : null}
    </header>
  );
}

function TablePanel({ columns = 5, rows = 5 }: { columns?: number; rows?: number }) {
  return (
    <section className="panel data-table-wrap skeleton-table-panel" data-skeleton-region="table">
      <div
        className="skeleton-table-head"
        style={{ "--skeleton-columns": columns } as CSSProperties}
      >
        {Array.from({ length: columns }, (_, index) => (
          <Surface key={index} />
        ))}
      </div>
      {Array.from({ length: rows }, (_, row) => (
        <div
          className="skeleton-table-row"
          key={row}
          style={{ "--skeleton-columns": columns } as CSSProperties}
        >
          {Array.from({ length: columns }, (_, column) => (
            <Surface key={column} />
          ))}
        </div>
      ))}
    </section>
  );
}

function FormPanel({ fields = 5, wide = false }: { fields?: number; wide?: boolean }) {
  return (
    <aside
      className={`panel form-panel skeleton-form-panel ${wide ? "form-panel-wide" : ""}`.trim()}
      data-skeleton-region="form"
    >
      <Surface className="skeleton-subtitle" />
      <Surface className="skeleton-copy" />
      <div className="resource-form skeleton-form-fields">
        {Array.from({ length: fields }, (_, index) => (
          <div className="form-field" key={index}>
            <Surface className="skeleton-label" />
            <Surface className="skeleton-control" />
          </div>
        ))}
        <Surface className="skeleton-button skeleton-submit" />
      </div>
    </aside>
  );
}

function ProgressStrip({ count, kind }: { count: number; kind: "recovery" | "wizard" }) {
  return (
    <ol
      className={kind === "recovery" ? "recovery-progress" : "wizard-progress"}
      data-skeleton-region={`${kind}-progress`}
    >
      {Array.from({ length: count }, (_, index) => (
        <li className={index === 0 ? "current" : ""} key={index}>
          <span>{index + 1}</span>
          <div className="skeleton-progress-text">
            <Surface className="skeleton-progress-label" />
          </div>
        </li>
      ))}
    </ol>
  );
}

export function AuthenticationLoading() {
  return (
    <main className="login-page route-skeleton" id="main-content" aria-busy="true">
      <section className="login-context skeleton-login-context" aria-hidden="true">
        <div className="brand-mark">HC</div>
        <Surface className="skeleton-auth-eyebrow" />
        <Surface className="skeleton-auth-title" />
        <Surface className="skeleton-auth-intro" />
        <div className="capability-list skeleton-capability-list">
          {Array.from({ length: 3 }, (_, index) => (
            <article key={index}>
              <Surface className="skeleton-icon" />
              <div className="skeleton-stack">
                <Surface className="skeleton-subtitle" />
                <Surface className="skeleton-copy" />
              </div>
            </article>
          ))}
        </div>
      </section>
      <section className="login-panel skeleton-login-panel" aria-hidden="true">
        <div className="skeleton-stack">
          <Surface className="skeleton-kicker" />
          <Surface className="skeleton-subtitle" />
          <Surface className="skeleton-copy skeleton-copy-wide" />
        </div>
        <div className="login-form">
          {Array.from({ length: 2 }, (_, index) => (
            <div className="field-group" key={index}>
              <Surface className="skeleton-label" />
              <Surface className="skeleton-control" />
            </div>
          ))}
          <Surface className="skeleton-button skeleton-submit" />
        </div>
        <Surface className="skeleton-copy skeleton-copy-wide" />
      </section>
      <span className="sr-only" role="status">
        Loading secure sign in
      </span>
    </main>
  );
}

function SidebarLoading() {
  const navigationGroups = [5, 5, 2] as const;
  return (
    <aside
      className="sidebar skeleton-bootstrap-sidebar"
      data-skeleton-region="bootstrap-sidebar"
      aria-hidden="true"
    >
      <div className="planner-wordmark skeleton-bootstrap-wordmark">
        <span className="wordmark-symbol">PF</span>
        <span>
          <strong>Plan Foundry</strong>
          <small>Decision support</small>
        </span>
      </div>
      <div className="planner-nav skeleton-sidebar-nav">
        {navigationGroups.map((count, groupIndex) => (
          <div className="skeleton-nav-group" key={groupIndex}>
            <Surface className="skeleton-nav-label" />
            {Array.from({ length: count }, (_, rowIndex) => (
              <Surface className="skeleton-nav-row" key={rowIndex} />
            ))}
          </div>
        ))}
      </div>
      <div className="sidebar-foot skeleton-bootstrap-foot">
        <span className="live-dot" />
        <span>
          <Surface className="skeleton-copy" />
          <Surface className="skeleton-label" />
        </span>
      </div>
    </aside>
  );
}

function TopbarLoading() {
  return (
    <header
      className="planner-topbar skeleton-bootstrap-topbar"
      data-skeleton-region="bootstrap-topbar"
      aria-hidden="true"
    >
      <Surface className="skeleton-mobile-menu" />
      <div className="skeleton-topbar-factory">
        <Surface className="skeleton-label" />
        <div>
          <Surface className="skeleton-subtitle" />
          <Surface className="skeleton-copy" />
        </div>
      </div>
      <div className="skeleton-topbar-user">
        <Surface className="skeleton-chip" />
        <div className="skeleton-topbar-user-copy">
          <Surface className="skeleton-subtitle" />
          <Surface className="skeleton-label" />
        </div>
        <Surface className="skeleton-topbar-action" />
      </div>
    </header>
  );
}

export function AuthenticatedBootstrapLoading() {
  return (
    <div
      className="planner-shell skeleton-bootstrap-shell"
      data-skeleton-region="authenticated-bootstrap"
    >
      <SidebarLoading />
      <div className="planner-main">
        <TopbarLoading />
        <DashboardLoading />
      </div>
    </div>
  );
}

export function AuthenticatedFallbackLoading() {
  return (
    <LoadingFrame label="Loading planning workspace">
      <Heading />
      <section className="panel skeleton-safety-panel">
        <PanelHeader />
        <div className="panel-body skeleton-stack">
          <Surface className="skeleton-copy skeleton-copy-wide" />
          <Surface className="skeleton-control" />
          <Surface className="skeleton-control" />
        </div>
      </section>
    </LoadingFrame>
  );
}

export function DashboardLoading() {
  return (
    <LoadingFrame label="Loading factory dashboard">
      <Heading />
      <KpiStrip />
      <div className="workspace-grid" data-skeleton-region="dashboard-workspace">
        <section className="panel skeleton-dashboard-readiness">
          <PanelHeader />
          <div className="panel-body skeleton-action-list">
            {Array.from({ length: 6 }, (_, index) => (
              <Surface className="skeleton-action-row" key={index} />
            ))}
          </div>
        </section>
        <aside className="panel skeleton-dashboard-actions">
          <PanelHeader />
          <div className="panel-body skeleton-action-list">
            {Array.from({ length: 3 }, (_, index) => (
              <Surface className="skeleton-action-row" key={index} />
            ))}
          </div>
        </aside>
      </div>
    </LoadingFrame>
  );
}

export function DataPageLoading({
  formFirst = false,
  label = "Loading master data",
}: {
  formFirst?: boolean;
  label?: string;
}) {
  return (
    <LoadingFrame label={label}>
      <Heading />
      <div className="data-layout" data-skeleton-region="data-layout">
        {formFirst ? <FormPanel /> : <TablePanel columns={5} rows={5} />}
        {formFirst ? <TablePanel columns={5} rows={5} /> : <FormPanel />}
      </div>
    </LoadingFrame>
  );
}

export function CalendarLoading() {
  return (
    <LoadingFrame label="Loading resource calendars">
      <Heading />
      <div className="calendar-workflow" data-skeleton-region="calendar-workflow">
        <FormPanel fields={9} wide />
        <TablePanel columns={4} rows={3} />
        <FormPanel fields={6} wide />
      </div>
    </LoadingFrame>
  );
}

export function TablePageLoading({
  badge = true,
  columns = 6,
  label = "Loading records",
}: {
  badge?: boolean;
  columns?: number;
  label?: string;
}) {
  return (
    <LoadingFrame label={label}>
      <Heading badge={badge} />
      <TablePanel columns={columns} rows={6} />
    </LoadingFrame>
  );
}

export function ImportLoading() {
  return (
    <LoadingFrame label="Loading import centre">
      <Heading />
      <div className="workspace-grid" data-skeleton-region="import-workspace">
        {Array.from({ length: 2 }, (_, index) => (
          <section className="panel skeleton-import-panel" key={index}>
            <PanelHeader action={index === 0} />
            <div className="panel-body skeleton-stack">
              <div className="form-grid">
                <Surface className="skeleton-control" />
                <Surface className="skeleton-control" />
              </div>
              <Surface className="skeleton-dropzone" />
              <Surface className="skeleton-button skeleton-submit" />
            </div>
          </section>
        ))}
      </div>
    </LoadingFrame>
  );
}

export function ScheduleListLoading() {
  return (
    <LoadingFrame className="schedule-page" label="Loading schedule runs">
      <Heading actions={2} />
      <section className="panel schedule-filters" data-skeleton-region="schedule-filters">
        {Array.from({ length: 6 }, (_, index) => (
          <div className="skeleton-filter" key={index}>
            <Surface className="skeleton-label" />
            <Surface className="skeleton-control" />
          </div>
        ))}
      </section>
      <TablePanel columns={8} rows={5} />
    </LoadingFrame>
  );
}

export function ScheduleWizardLoading() {
  return (
    <LoadingFrame className="schedule-page" label="Loading schedule studio">
      <Heading badge={false} />
      <div className="wizard-shell" data-skeleton-region="wizard-shell">
        <ProgressStrip count={6} kind="wizard" />
        <section className="panel wizard-panel skeleton-wizard-panel">
          <div className="wizard-section skeleton-stack">
            <Surface className="skeleton-kicker" />
            <Surface className="skeleton-title" />
            <Surface className="skeleton-description" />
            <div className="form-grid skeleton-wizard-fields">
              {Array.from({ length: 4 }, (_, index) => (
                <Surface className="skeleton-control" key={index} />
              ))}
            </div>
            <Surface className="skeleton-list-box" />
          </div>
          <footer className="wizard-actions skeleton-footer-actions">
            <Surface className="skeleton-button" />
            <Surface className="skeleton-button" />
          </footer>
        </section>
      </div>
    </LoadingFrame>
  );
}

export function ScheduleDetailLoading() {
  return (
    <LoadingFrame className="schedule-page" label="Loading schedule evidence">
      <header className="schedule-detail-header skeleton-detail-heading">
        <div className="skeleton-heading-copy">
          <Surface className="skeleton-kicker" />
          <Surface className="skeleton-title" />
          <Surface className="skeleton-description" />
        </div>
        <div className="heading-actions skeleton-heading-actions">
          {Array.from({ length: 3 }, (_, index) => (
            <Surface className="skeleton-button" key={index} />
          ))}
        </div>
      </header>
      <KpiStrip compact count={8} />
      <div className="schedule-tabs skeleton-tabs" data-skeleton-region="schedule-tabs">
        {Array.from({ length: 6 }, (_, index) => (
          <Surface key={index} />
        ))}
      </div>
      <section className="panel schedule-tab-panel skeleton-evidence-panel">
        <PanelHeader action />
        <Surface className="skeleton-chart" />
      </section>
    </LoadingFrame>
  );
}

export function ComparisonLoading() {
  return (
    <LoadingFrame className="schedule-page" label="Loading schedule comparison">
      <Heading actions={2} />
      <Surface className="skeleton-notice" />
      <TablePanel columns={4} rows={8} />
      <div className="comparison-grid" data-skeleton-region="comparison-grid">
        <section className="panel skeleton-chart-panel">
          <PanelHeader />
          <Surface className="skeleton-chart" />
        </section>
        <section className="panel skeleton-findings-panel">
          <PanelHeader />
          <div className="panel-body skeleton-stack">
            {Array.from({ length: 5 }, (_, index) => (
              <Surface className="skeleton-copy skeleton-copy-wide" key={index} />
            ))}
          </div>
        </section>
      </div>
    </LoadingFrame>
  );
}

export function RecoveryLoading() {
  return (
    <LoadingFrame className="schedule-page" label="Loading disruption recovery">
      <Heading badge={false} />
      <section className="recovery-shell" data-skeleton-region="recovery-shell">
        <ProgressStrip count={5} kind="recovery" />
        <div className="panel recovery-panel">
          <div className="recovery-section skeleton-recovery-section">
            <Surface className="skeleton-kicker" />
            <Surface className="skeleton-title" />
            <Surface className="skeleton-description" />
            <section className="observed-time-station skeleton-clock">
              <header>
                <div>
                  <Surface className="skeleton-kicker" />
                  <Surface className="skeleton-subtitle" />
                </div>
                <Surface className="skeleton-chip" />
              </header>
              <div className="observed-time-grid" data-skeleton-region="clock-controls">
                {Array.from({ length: 3 }, (_, index) => (
                  <div className="form-field" key={index}>
                    <Surface className="skeleton-label" />
                    <Surface className="skeleton-control" />
                  </div>
                ))}
              </div>
              <div className="observed-time-evidence" data-skeleton-region="clock-evidence">
                {Array.from({ length: 3 }, (_, index) => (
                  <div key={index}>
                    <Surface className="skeleton-label" />
                    <Surface className="skeleton-copy" />
                  </div>
                ))}
              </div>
            </section>
            <div className="state-counts" data-skeleton-region="state-counts">
              {Array.from({ length: 3 }, (_, index) => (
                <article key={index}>
                  <Surface className="skeleton-value" />
                  <Surface className="skeleton-label" />
                </article>
              ))}
            </div>
            <div className="skeleton-empty-guidance">
              <Surface className="skeleton-copy" />
              <Surface className="skeleton-description" />
            </div>
          </div>
          <footer className="wizard-actions skeleton-footer-actions">
            <Surface className="skeleton-button" />
            <Surface className="skeleton-button" />
          </footer>
        </div>
      </section>
    </LoadingFrame>
  );
}

export function SimulationLoading() {
  return (
    <LoadingFrame className="schedule-page" label="Loading interactive experiments">
      <Heading badge={false} />
      <div className="simulation-layout" data-skeleton-region="simulation-layout">
        <section className="panel simulation-form skeleton-simulation-form">
          <PanelHeader />
          <div className="simulation-form-body skeleton-stack">
            {Array.from({ length: 7 }, (_, index) => (
              <div className="form-field" key={index}>
                <Surface className="skeleton-label" />
                <Surface className="skeleton-control" />
              </div>
            ))}
            <Surface className="skeleton-button skeleton-submit" />
          </div>
        </section>
        <section className="simulation-results">
          <section className="panel skeleton-results-panel">
            <PanelHeader />
            <Surface className="skeleton-chart" />
          </section>
        </section>
      </div>
    </LoadingFrame>
  );
}

export function OrderDetailLoading() {
  return (
    <LoadingFrame label="Loading order snapshot">
      <Heading actions={1} />
      <KpiStrip />
      <TablePanel columns={5} rows={5} />
    </LoadingFrame>
  );
}

export function ProductDetailLoading() {
  return (
    <LoadingFrame label="Loading product routing">
      <Heading actions={1} />
      <section className="panel product-routing-form skeleton-product-form">
        <div className="form-grid skeleton-stack">
          {Array.from({ length: 3 }, (_, index) => (
            <Surface className="skeleton-control" key={index} />
          ))}
        </div>
        <section className="skeleton-operation-card">
          <Surface className="skeleton-subtitle" />
          <div className="form-grid">
            {Array.from({ length: 8 }, (_, index) => (
              <Surface className="skeleton-control" key={index} />
            ))}
          </div>
        </section>
      </section>
    </LoadingFrame>
  );
}

export function SettingsLoading() {
  return (
    <LoadingFrame label="Loading settings and access">
      <Heading badge={false} />
      <KpiStrip />
      <section className="panel skeleton-settings-panel">
        <PanelHeader />
        <div className="panel-body skeleton-stack">
          <Surface className="skeleton-copy skeleton-copy-wide" />
          <Surface className="skeleton-description" />
        </div>
      </section>
    </LoadingFrame>
  );
}

export function DiagnosticLoading() {
  return (
    <main className="workspace route-skeleton" id="main-content" aria-busy="true">
      <div className="skeleton-content" aria-hidden="true">
        <header className="page-heading skeleton-heading">
          <div className="skeleton-heading-copy">
            <Surface className="skeleton-kicker" />
            <Surface className="skeleton-title" />
            <Surface className="skeleton-description" />
          </div>
          <Surface className="skeleton-chip" />
        </header>
        <section className="diagnostic-grid">
          {Array.from({ length: 3 }, (_, index) => (
            <article className="diagnostic-card skeleton-stack" key={index}>
              <Surface className="skeleton-icon" />
              <Surface className="skeleton-kicker" />
              <Surface className="skeleton-subtitle" />
              <Surface className="skeleton-copy" />
            </article>
          ))}
        </section>
        <section className="evidence-panel skeleton-evidence-summary">
          <Surface className="skeleton-subtitle" />
          <div className="skeleton-stack">
            {Array.from({ length: 4 }, (_, index) => (
              <Surface className="skeleton-control" key={index} />
            ))}
          </div>
        </section>
      </div>
      <span className="sr-only" role="status">
        Loading authentication diagnostic
      </span>
    </main>
  );
}
