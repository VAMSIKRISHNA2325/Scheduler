import { PageErrorState } from "@/components/feedback/page-error-state";
import { RecoveryConsole } from "@/components/recovery/recovery-console";
import {
  buildScheduleLabels,
  ApiEnvelope,
  ScheduleDetail,
} from "@/components/schedules/schedule-model";
import { apiRequest } from "@/lib/api/client";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function DisruptSchedulePage({
  params,
}: {
  params: Promise<{ runId: string }>;
}) {
  const context = await getAppContext();
  const { runId } = await params;
  const result = await loadPageData(
    () =>
      Promise.all([
        apiRequest<ApiEnvelope<ScheduleDetail>>(
          `factories/${context.factoryId}/schedules/${runId}`,
          { accessToken: context.accessToken, timeoutMs: 10_000 },
        ),
        getFactoryResources(context, "machines"),
        getFactoryResources(context, "workers"),
        getFactoryResources(context, "orders"),
      ]),
    { notFoundOn404: true, subject: "Disruption recovery" },
  );
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [detailResponse, machineResources, workerResources, orderResources] = result.data;
  const detail = detailResponse.data;
  const labels = buildScheduleLabels({
    machines: machineResources,
    orders: orderResources,
    workers: workerResources,
  });
  const planningStart = new Date(detail.planningStartAt).getTime();
  const orders = orderResources.map((item) => ({
    code: item.code,
    id: item.id,
    materialReadyMinute: Math.round(
      (new Date(String(item.attributes.material_ready_at)).getTime() - planningStart) / 60_000,
    ),
    priority: Number(item.attributes.priority),
    released: item.attributes.status === "RELEASED",
  }));
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page schedule-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Source · {detail.name}</p>
          <h1>Recover from disruption</h1>
          <p>
            Current time, interruptions, affected sets, and repair policies remain explicit and
            reviewable.
          </p>
        </div>
      </header>
      <RecoveryConsole
        canManage={role === "ADMIN" || role === "PLANNER"}
        detail={detail}
        factoryId={context.factoryId}
        labels={labels}
        machines={machineResources.map((item) => ({
          id: item.id,
          label: labels.machines[item.id] ?? item.code,
        }))}
        orders={orders}
        timezone={context.factory.factoryTimezone}
        workers={workerResources.map((item) => ({
          id: item.id,
          label: labels.workers[item.id] ?? item.code,
        }))}
      />
    </main>
  );
}
