import { PageErrorState } from "@/components/feedback/page-error-state";
import { ScheduleDetailView } from "@/components/schedules/schedule-detail";
import {
  buildScheduleLabels,
  type ApiEnvelope,
  type ScheduleDetail,
} from "@/components/schedules/schedule-model";
import { apiRequest } from "@/lib/api/client";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function ScheduleDetailPage({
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
    { notFoundOn404: true, subject: "Schedule detail" },
  );
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [detailResponse, machines, workers, orders] = result.data;
  const detail = detailResponse.data;
  const labels = buildScheduleLabels({ machines, orders, workers });
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page schedule-page" id="main-content">
      <ScheduleDetailView
        canManage={role === "ADMIN" || role === "PLANNER"}
        detail={detail}
        factoryId={context.factoryId}
        labels={labels}
        timezone={context.factory.factoryTimezone}
      />
    </main>
  );
}
