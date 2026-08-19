import { redirect } from "next/navigation";

import { PageErrorState } from "@/components/feedback/page-error-state";
import { ScheduleWizard } from "@/components/schedules/schedule-wizard";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function NewSchedulePage() {
  const context = await getAppContext();
  const result = await loadPageData(() => getFactoryResources(context, "orders"), {
    subject: "Schedule setup",
  });
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const items = result.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  if (role !== "ADMIN" && role !== "PLANNER") redirect("/schedules");
  const orders = items
    .filter((item) => item.attributes.status === "RELEASED")
    .map((item) => ({
      code: item.code,
      dueAt: String(item.attributes.due_at),
      id: item.id,
      priority: Number(item.attributes.priority),
      quantity: Number(item.attributes.quantity),
    }));
  const orderLabels = Object.fromEntries(items.map((item) => [item.id, item.code]));
  return (
    <main className="planner-page schedule-page" id="main-content">
      <header className="planner-page-heading compact-heading">
        <div>
          <p className="page-kicker">Schedule studio · six controlled decisions</p>
          <h1>Create a schedule</h1>
          <p>Validate the exact snapshot before starting any dispatching or optimisation work.</p>
        </div>
      </header>
      <ScheduleWizard factoryId={context.factoryId} orderLabels={orderLabels} orders={orders} />
    </main>
  );
}
