import { render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/shell/app-shell";
import type { AppContext } from "@/lib/app-context";

const navigation = vi.hoisted(() => ({ props: [] as Array<Record<string, unknown>> }));

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & {
    children: ReactNode;
    href: string;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));
vi.mock("@/components/auth/sign-out-button", () => ({
  SignOutButton: () => <button type="button">Sign out</button>,
}));
vi.mock("@/components/shell/planner-navigation", () => ({
  PlannerNavigation: (props: Record<string, unknown>) => {
    navigation.props.push(props);
    return <nav aria-label={props.mobile ? "Mobile navigation" : "Desktop navigation"} />;
  },
}));

const context: AppContext = {
  accessToken: "must-never-reach-client-navigation",
  factory: {
    factoryCode: "F-01",
    factoryId: "11111111-1111-4111-8111-111111111111",
    factoryName: "Demo Factory",
    factoryTimezone: "Asia/Singapore",
    role: "ADMIN",
  },
  factoryId: "11111111-1111-4111-8111-111111111111",
  me: {
    accessState: "ACTIVE",
    memberships: [
      {
        factoryCode: "F-01",
        factoryId: "11111111-1111-4111-8111-111111111111",
        factoryName: "Demo Factory",
        factoryTimezone: "Asia/Singapore",
        role: "ADMIN",
      },
    ],
    user: {
      displayName: "Approved Admin",
      email: "admin@example.test",
      id: "22222222-2222-4222-8222-222222222222",
    },
  },
};

describe("AppShell client boundary", () => {
  beforeEach(() => {
    navigation.props.length = 0;
  });

  it("passes only authorization-safe navigation props to the client component", () => {
    render(
      <AppShell context={context}>
        <p>Page content</p>
      </AppShell>,
    );

    expect(screen.getByText("Page content")).toBeInTheDocument();
    expect(navigation.props).toEqual([{ admin: true }, { admin: true, mobile: true }]);
    expect(JSON.stringify(navigation.props)).not.toContain(context.accessToken);
    expect(JSON.stringify(navigation.props)).not.toContain(context.factoryId);
  });
});
