"use client";

import {
  Boxes,
  CalendarDays,
  CircleDot,
  ClipboardList,
  FileSpreadsheet,
  Gauge,
  LoaderCircle,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Users,
  Wrench,
  Zap,
} from "lucide-react";
import Link, { useLinkStatus } from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

const primaryNavigation = [
  ["Dashboard", "/dashboard", Gauge],
  ["Orders", "/orders", ClipboardList],
  ["Schedules", "/schedules", SlidersHorizontal],
  ["Disruptions", "/disruptions", Zap],
  ["Experiments", "/experiments", Sparkles],
] as const;

const masterNavigation = [
  ["Machines", "/master-data/machines", Wrench],
  ["Workers", "/master-data/workers", Users],
  ["Skills", "/master-data/skills", ShieldCheck],
  ["Calendars", "/master-data/calendars", CalendarDays],
  ["Products & routings", "/master-data/products", Boxes],
] as const;

const operationsNavigation = [
  ["Imports", "/imports", FileSpreadsheet],
  ["Settings", "/settings", Settings],
] as const;

function LinkStatus({ label }: { label: string }) {
  const { pending } = useLinkStatus();
  return (
    <>
      <span aria-hidden="true" className={`nav-pending-indicator${pending ? " is-pending" : ""}`}>
        <LoaderCircle />
      </span>
      {pending ? (
        <span className="sr-only" role="status">
          Loading {label}
        </span>
      ) : null}
    </>
  );
}

function routeIsActive(pathname: string, href: string): boolean {
  return pathname === href || (href !== "/dashboard" && pathname.startsWith(`${href}/`));
}

function NavigationLink({
  href,
  icon: Icon,
  label,
  pathname,
}: {
  href: string;
  icon: typeof Gauge;
  label: string;
  pathname: string;
}) {
  const active = routeIsActive(pathname, href);
  return (
    <Link aria-current={active ? "page" : undefined} href={href}>
      <Icon aria-hidden="true" />
      <span className="nav-link-label">{label}</span>
      {active ? <CircleDot aria-hidden="true" className="nav-current-indicator" /> : null}
      <LinkStatus label={label} />
    </Link>
  );
}

function NavigationLinks({ admin, pathname }: { admin: boolean; pathname: string }) {
  return (
    <nav aria-label="Planner navigation" className="planner-nav">
      <p className="nav-label">Plan</p>
      {primaryNavigation.map(([label, href, Icon]) => (
        <NavigationLink href={href} icon={Icon} key={href} label={label} pathname={pathname} />
      ))}
      <p className="nav-label">Master data</p>
      {masterNavigation.map(([label, href, Icon]) => (
        <NavigationLink href={href} icon={Icon} key={href} label={label} pathname={pathname} />
      ))}
      <p className="nav-label">Operations</p>
      {operationsNavigation.map(([label, href, Icon]) => (
        <NavigationLink href={href} icon={Icon} key={href} label={label} pathname={pathname} />
      ))}
      {admin ? (
        <NavigationLink href="/audit" icon={ShieldCheck} label="Audit log" pathname={pathname} />
      ) : null}
    </nav>
  );
}

export function PlannerNavigation({ admin, mobile = false }: { admin: boolean; mobile?: boolean }) {
  const pathname = usePathname();
  const detailsRef = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    if (detailsRef.current) detailsRef.current.open = false;
  }, [pathname]);

  if (!mobile) return <NavigationLinks admin={admin} pathname={pathname} />;

  return (
    <details className="mobile-navigation" ref={detailsRef}>
      <summary>Menu</summary>
      <NavigationLinks admin={admin} pathname={pathname} />
    </details>
  );
}
