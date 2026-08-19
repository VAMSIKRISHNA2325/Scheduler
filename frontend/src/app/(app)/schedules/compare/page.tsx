import Link from "next/link";

import { EmptyState } from "@/components/feedback/empty-state";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { ScheduleComparisonView } from "@/components/schedules/schedule-comparison";
import {
  buildScheduleLabels,
  ApiEnvelope,
  ScheduleComparisonData,
  ScheduleDetail,
} from "@/components/schedules/schedule-model";
import { apiRequest } from "@/lib/api/client";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function CompareSchedulesPage({
  searchParams,
}: {
  searchParams: Promise<{ ids?: string }>;
}) {
  const context = await getAppContext();
  const values = (await searchParams).ids?.split(",").filter(Boolean) ?? [];
  const ids = [...new Set(values)].slice(0, 5);
  if (ids.length < 2)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <EmptyState
          action={
            <Link className="primary-button" href="/schedules">
              Choose schedules
            </Link>
          }
          description="The comparison uses the first selected run as its reference."
          panel
          title="Select two to five schedule runs."
        />
      </main>
    );
  const result = await loadPageData(
    () =>
      Promise.all([
        apiRequest<ApiEnvelope<ScheduleComparisonData>>(
          `factories/${context.factoryId}/schedules/compare`,
          {
            accessToken: context.accessToken,
            body: { runIds: ids },
            method: "POST",
            timeoutMs: 10_000,
          },
        ),
        Promise.all(
          ids.map(
            async (id) =>
              (
                await apiRequest<ApiEnvelope<ScheduleDetail>>(
                  `factories/${context.factoryId}/schedules/${id}`,
                  { accessToken: context.accessToken, timeoutMs: 10_000 },
                )
              ).data,
          ),
        ),
        getFactoryResources(context, "machines"),
        getFactoryResources(context, "workers"),
        getFactoryResources(context, "orders"),
      ]),
    { subject: "Schedule comparison" },
  );
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [comparisonResponse, details, machines, workers, orders] = result.data;
  const labels = buildScheduleLabels({ machines, orders, workers });
  return (
    <main className="planner-page schedule-page" id="main-content">
      <ScheduleComparisonView
        comparison={comparisonResponse.data}
        details={details}
        labels={labels}
        timezone={context.factory.factoryTimezone}
      />
    </main>
  );
}
