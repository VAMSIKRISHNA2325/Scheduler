import Link from "next/link";

import { SignOutButton } from "@/components/auth/sign-out-button";
import { PlannerNavigation } from "@/components/shell/planner-navigation";
import type { AppContext } from "@/lib/app-context";

export function AppShell({
  children,
  context,
}: Readonly<{ children: React.ReactNode; context: AppContext }>) {
  const membership = context.me.memberships.find((item) => item.factoryId === context.factoryId);
  const admin = membership?.role === "ADMIN";
  return (
    <div className="planner-shell">
      <aside className="sidebar">
        <Link className="planner-wordmark" href="/dashboard">
          <span className="wordmark-symbol" aria-hidden="true">
            PF
          </span>
          <span>
            <strong>Plan Foundry</strong>
            <small>Decision support</small>
          </span>
        </Link>
        <PlannerNavigation admin={admin} />
        <div className="sidebar-foot">
          <span className="live-dot" aria-hidden="true" />
          <span>
            <strong>Backend connected</strong>
            <small>FastAPI · Supabase</small>
          </span>
        </div>
      </aside>
      <div className="planner-main">
        <header className="planner-topbar">
          <PlannerNavigation admin={admin} mobile />
          <div className="factory-identity">
            <small>Active factory</small>
            <strong>{context.factory.factoryName}</strong>
            <span>
              {context.factory.factoryCode} · {context.factory.factoryTimezone}
            </span>
          </div>
          <div className="user-identity">
            <span className="role-chip">{membership?.role ?? "VIEWER"}</span>
            <span>
              <strong>{context.me.user.displayName}</strong>
              <small>{context.me.user.email}</small>
            </span>
            <SignOutButton />
          </div>
        </header>
        {children}
      </div>
    </div>
  );
}
