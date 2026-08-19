import { ScheduleList } from "@/components/schedules/schedule-list";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { apiRequest } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { getAppContext } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

interface Envelope<T> {
  data: T;
}

export default async function SchedulesPage() {
  const context = await getAppContext();
  const result = await loadPageData(
    () =>
      apiRequest<Envelope<components["schemas"]["ScheduleRunSummary"][]>>(
        `factories/${context.factoryId}/schedules`,
        { accessToken: context.accessToken, timeoutMs: 10_000 },
      ),
    { subject: "Schedule runs" },
  );
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page schedule-page" id="main-content">
      <ScheduleList
        canDelete={role === "ADMIN"}
        canManage={role === "ADMIN" || role === "PLANNER"}
        factoryId={context.factoryId}
        runs={result.data.data}
      />
    </main>
  );
}
