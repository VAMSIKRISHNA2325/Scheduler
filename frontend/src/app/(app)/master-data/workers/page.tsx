import { ActiveState, ResourceTable } from "@/components/master-data/resource-table";
import { WorkerForm } from "@/components/master-data/worker-form";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function WorkersPage() {
  const context = await getAppContext();
  const result = await loadPageData(
    () =>
      Promise.all([
        getFactoryResources(context, "workers"),
        getFactoryResources(context, "calendars"),
        getFactoryResources(context, "skills"),
      ]),
    { subject: "Workers and capacity" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [items, calendars, skills] = result.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Master data · people</p>
          <h1>Workers & capacity</h1>
          <p>
            Qualification, working time, overtime bounds and exposure-index limits become hard
            scheduling inputs.
          </p>
        </div>
        <span className="data-chip">{items.length} workers</span>
      </header>
      <div className="data-layout">
        <ResourceTable
          columns={[
            {
              label: "Worker",
              value: (item) => (
                <>
                  <span className="code-value">{item.code}</span>
                  <br />
                  {item.name}
                </>
              ),
            },
            {
              label: "Regular / OT",
              value: (item) =>
                `${String(item.attributes.regular_capacity_minutes_per_day ?? 0)} / ${String(item.attributes.max_overtime_minutes_per_day ?? 0)} min`,
            },
            {
              label: "Exposure limit",
              value: (item) => String(item.attributes.risk_exposure_limit_per_day ?? "—"),
            },
            {
              label: "INR / hour",
              value: (item) =>
                `₹${(Number(item.attributes.hourly_cost_paise ?? 0) / 100).toFixed(2)}`,
            },
            { label: "State", value: (item) => <ActiveState active={item.active} /> },
          ]}
          emptyMessage="Add skills and a worker calendar before creating a worker."
          items={items}
        />
        <WorkerForm
          calendars={calendars}
          canEdit={role === "ADMIN" || role === "PLANNER"}
          factoryId={context.factoryId}
          skills={skills}
        />
      </div>
    </main>
  );
}
