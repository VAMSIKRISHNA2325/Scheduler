import { AlertTriangle, ArrowRight } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/feedback/empty-state";
import { PageErrorState } from "@/components/feedback/page-error-state";
import {
  formatBasisPoints,
  formatMinutes,
  labelAlgorithm,
  type ApiEnvelope,
  type ScheduleRun,
} from "@/components/schedules/schedule-model";
import { ScheduleStatusBadge } from "@/components/schedules/status-badge";
import { apiRequest } from "@/lib/api/client";
import { getAppContext } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function DisruptionsPage() {
  const context = await getAppContext();
  const role = context.me.memberships.find(
    (membership) => membership.factoryId === context.factoryId,
  )?.role;
  const canManage = role === "ADMIN" || role === "PLANNER";
  const result = await loadPageData(
    () =>
      apiRequest<ApiEnvelope<ScheduleRun[]>>(`factories/${context.factoryId}/schedules`, {
        accessToken: context.accessToken,
        timeoutMs: 10_000,
      }),
    { subject: "Disruption console" },
  );
  if (!result.ok)
    return (
      <main className="planner-page schedule-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const feasible = result.data.data.filter(
    (run) => run.status === "FEASIBLE" || run.status === "OPTIMAL",
  );
  return (
    <main className="planner-page schedule-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Dynamic recovery · immutable alternatives</p>
          <h1>Disruption console</h1>
          <p>
            Select the accepted shop-floor plan, record explicit events, preview the affected set,
            and persist a bounded repair.
          </p>
        </div>
      </header>
      {feasible.some((run) => run.isPublished) ? null : (
        <div className="snapshot-warning" role="alert">
          <AlertTriangle aria-hidden="true" />
          <div>
            <strong>No published feasible schedule is available.</strong>
            <p>
              You can explore an unpublished result, but publish the accepted plan before
              operational recovery.
            </p>
          </div>
        </div>
      )}
      <section className="panel data-table-wrap">
        {feasible.length ? (
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Source schedule</th>
                <th scope="col">Status</th>
                <th scope="col">Method</th>
                <th scope="col">On time</th>
                <th scope="col">Makespan</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {feasible.map((run) => (
                <tr key={run.id}>
                  <td>
                    <Link className="table-link" href={`/schedules/${run.id}`}>
                      {run.name}
                    </Link>
                    <small className="table-secondary">
                      {run.isPublished ? "Published reference" : "Unpublished exploration"}
                    </small>
                  </td>
                  <td>
                    <ScheduleStatusBadge status={run.status} />
                  </td>
                  <td>{labelAlgorithm(run.algorithm)}</td>
                  <td>{formatBasisPoints(run.metrics?.onTimeRateBp)}</td>
                  <td>{formatMinutes(run.metrics?.makespanMinutes)}</td>
                  <td>
                    <Link
                      className="secondary-button"
                      href={canManage ? `/schedules/${run.id}/disrupt` : `/schedules/${run.id}`}
                    >
                      {canManage ? "Record disruption" : "Open schedule"}{" "}
                      <ArrowRight aria-hidden="true" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState
            description="Create and validate a schedule before recording a disruption."
            title="No feasible schedules."
          />
        )}
      </section>
    </main>
  );
}
