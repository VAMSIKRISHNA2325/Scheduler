import { apiRequest } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { CalendarExceptionManager } from "@/components/master-data/calendar-exception-manager";
import { CalendarForm } from "@/components/master-data/calendar-form";
import { ActiveState, ResourceTable } from "@/components/master-data/resource-table";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function CalendarsPage() {
  const context = await getAppContext();
  const calendarsResult = await loadPageData(() => getFactoryResources(context, "calendars"), {
    subject: "Resource calendars",
  });
  if (!calendarsResult.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={calendarsResult.failure} variant="page" />
      </main>
    );
  const items = calendarsResult.data;
  const exceptionsResult = await loadPageData(
    () =>
      Promise.all(
        items.map((calendar) =>
          apiRequest<{ data: components["schemas"]["CalendarExceptionDetail"][] }>(
            `factories/${context.factoryId}/calendars/${calendar.id}/exceptions`,
            { accessToken: context.accessToken },
          ),
        ),
      ),
    { subject: "Calendar overrides" },
  );
  const exceptions = exceptionsResult.ok
    ? exceptionsResult.data.flatMap((response) => response.data)
    : [];
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Master data · availability</p>
          <h1>Resource calendars</h1>
          <p>Weekly local-time availability expands to UTC minutes only when a run is built.</p>
        </div>
        <span className="data-chip">{context.factory.factoryTimezone}</span>
      </header>
      <div className="calendar-workflow">
        <CalendarForm
          canEdit={role === "ADMIN" || role === "PLANNER"}
          factoryId={context.factoryId}
        />
        <ResourceTable
          columns={[
            { label: "Name", value: (item) => <span className="code-value">{item.name}</span> },
            { label: "Timezone", value: (item) => String(item.attributes.timezone ?? "—") },
            {
              label: "Pattern days",
              value: (item) =>
                Object.keys((item.attributes.weekly_pattern as object | undefined) ?? {}).length,
            },
            { label: "State", value: (item) => <ActiveState active={item.active} /> },
          ]}
          emptyMessage="Create a calendar before adding machines or workers."
          items={items}
        />
        {exceptionsResult.ok ? (
          <CalendarExceptionManager
            calendars={items}
            canEdit={role === "ADMIN" || role === "PLANNER"}
            exceptions={exceptions}
            factoryId={context.factoryId}
          />
        ) : (
          <PageErrorState failure={exceptionsResult.failure} variant="panel" />
        )}
      </div>
    </main>
  );
}
