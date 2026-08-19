import { MachineForm } from "@/components/master-data/machine-form";
import { ActiveState, ResourceTable } from "@/components/master-data/resource-table";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function MachinesPage() {
  const context = await getAppContext();
  const result = await loadPageData(
    () =>
      Promise.all([
        getFactoryResources(context, "machines"),
        getFactoryResources(context, "calendars"),
      ]),
    { subject: "Machines" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [items, calendars] = result.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  const calendarNames = new Map(calendars.map((item) => [item.id, item.name]));
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Master data · capacity</p>
          <h1>Machines</h1>
          <p>
            Every machine requires an active availability calendar and an explicit modelled hourly
            cost.
          </p>
        </div>
        <span className="data-chip">{items.length} machines</span>
      </header>
      <div className="data-layout">
        <ResourceTable
          columns={[
            { label: "Code", value: (item) => <span className="code-value">{item.code}</span> },
            {
              label: "Name / type",
              value: (item) => (
                <>
                  {item.name}
                  <br />
                  <small>{String(item.attributes.machine_type ?? "—")}</small>
                </>
              ),
            },
            {
              label: "Calendar",
              value: (item) => calendarNames.get(String(item.attributes.calendar_id)) ?? "Unknown",
            },
            {
              label: "INR / hour",
              value: (item) =>
                `₹${(Number(item.attributes.hourly_cost_paise ?? 0) / 100).toFixed(2)}`,
            },
            { label: "State", value: (item) => <ActiveState active={item.active} /> },
          ]}
          emptyMessage="Create a calendar, then add the first machine."
          items={items}
        />
        <MachineForm
          calendars={calendars}
          canEdit={role === "ADMIN" || role === "PLANNER"}
          factoryId={context.factoryId}
        />
      </div>
    </main>
  );
}
