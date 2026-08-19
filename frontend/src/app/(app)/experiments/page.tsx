import { SimulationWorkspace } from "@/components/simulation/simulation-workspace";
import type { ApiEnvelope, ScheduleRun } from "@/components/schedules/schedule-model";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { apiRequest } from "@/lib/api/client";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function ExperimentsPage({
  searchParams,
}: {
  searchParams: Promise<{ schedule?: string }>;
}) {
  const context = await getAppContext();
  const role = context.me.memberships.find(
    (membership) => membership.factoryId === context.factoryId,
  )?.role;
  const result = await loadPageData(
    () =>
      Promise.all([
        apiRequest<ApiEnvelope<ScheduleRun[]>>(`factories/${context.factoryId}/schedules`, {
          accessToken: context.accessToken,
          timeoutMs: 10_000,
        }),
        getFactoryResources(context, "machines"),
      ]),
    { subject: "Interactive experiments" },
  );
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [runs, machineResources] = result.data;
  return (
    <main className="planner-page schedule-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Stochastic evaluation · modelled uncertainty</p>
          <h1>Interactive experiments</h1>
          <p>
            Evaluate a persisted deterministic plan under bounded processing variability, rework,
            and fixed downtime without mutating it.
          </p>
        </div>
      </header>
      <SimulationWorkspace
        canManage={role === "ADMIN" || role === "PLANNER"}
        factoryId={context.factoryId}
        initialScheduleId={(await searchParams).schedule}
        machines={machineResources.map((item) => ({
          id: item.id,
          label: `${item.code} / ${item.name}`,
        }))}
        runs={runs.data}
      />
    </main>
  );
}
