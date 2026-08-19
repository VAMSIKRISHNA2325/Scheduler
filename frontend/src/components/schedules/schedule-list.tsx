"use client";

import { GitCompareArrows, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import { FormStatus } from "@/components/feedback/form-status";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";

import {
  formatBasisPoints,
  formatMinutes,
  labelAlgorithm,
  labelObjective,
  type ScheduleRun,
} from "./schedule-model";
import { ScheduleStatusBadge } from "./status-badge";
import { ScheduleDeleteDialog } from "./schedule-delete-dialog";

export function ScheduleList({
  canDelete,
  canManage,
  factoryId,
  runs,
}: {
  canDelete: boolean;
  canManage: boolean;
  factoryId: string;
  runs: ScheduleRun[];
}) {
  const router = useRouter();
  const [algorithm, setAlgorithm] = useState("ALL");
  const [actionStatus, setActionStatus] = useState<FormStatusValue | null>(null);
  const [createdOn, setCreatedOn] = useState("");
  const [deletedRunIds, setDeletedRunIds] = useState<string[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<ScheduleRun | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [mode, setMode] = useState("ALL");
  const [published, setPublished] = useState("ALL");
  const [source, setSource] = useState("ALL");
  const [status, setStatus] = useState("ALL");
  const [selected, setSelected] = useState<string[]>([]);
  const visibleRuns = useMemo(
    () => runs.filter((run) => !deletedRunIds.includes(run.id)),
    [deletedRunIds, runs],
  );

  const filtered = useMemo(
    () =>
      visibleRuns.filter(
        (run) =>
          (algorithm === "ALL" || run.algorithm === algorithm) &&
          (mode === "ALL" || run.objectiveMode === mode) &&
          (status === "ALL" || run.status === status) &&
          (published === "ALL" || String(run.isPublished) === published) &&
          (source === "ALL" || (source === "RECOVERY") === Boolean(run.sourceScheduleRunId)) &&
          (!createdOn || run.createdAt.slice(0, 10) === createdOn),
      ),
    [algorithm, createdOn, mode, published, source, status, visibleRuns],
  );

  function toggle(runId: string) {
    setSelected((current) =>
      current.includes(runId)
        ? current.filter((item) => item !== runId)
        : current.length < 5
          ? [...current, runId]
          : current,
    );
  }

  async function deleteSchedule() {
    if (!deleteTarget || deleting) return;
    setActionStatus(null);
    setDeleting(true);
    try {
      await apiRequestWithSession(`factories/${factoryId}/schedules/${deleteTarget.id}`, {
        method: "DELETE",
      });
      setDeletedRunIds((current) => [...current, deleteTarget.id]);
      setSelected((current) => current.filter((item) => item !== deleteTarget.id));
      setDeleteTarget(null);
      setActionStatus({
        error: false,
        text: "Schedule deleted from active views. Its immutable evidence remains archived.",
      });
      router.refresh();
    } catch (error) {
      setDeleteTarget(null);
      setActionStatus(toFormStatus(error, "Schedule deletion"));
    } finally {
      setDeleting(false);
    }
  }

  const compareHref = `/schedules/compare?ids=${selected.join(",")}`;
  const selectedRun = selected.length === 1 ? filtered.find((run) => run.id === selected[0]) : null;
  return (
    <>
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Decision record · reproducible evidence</p>
          <h1>Schedules</h1>
          <p>Run dispatching rules and optimisers against immutable released-order snapshots.</p>
        </div>
        <div className="heading-actions">
          {selected.length >= 2 ? (
            <Link className="secondary-button" href={compareHref}>
              <GitCompareArrows aria-hidden="true" /> Compare {selected.length}
            </Link>
          ) : (
            <span className="secondary-button button-disabled" title="Select two to five runs">
              <GitCompareArrows aria-hidden="true" /> Compare
            </span>
          )}
          {canDelete ? (
            <button
              className="danger-button schedule-delete-button"
              disabled={!selectedRun}
              onClick={() => selectedRun && setDeleteTarget(selectedRun)}
              title={selectedRun ? `Delete ${selectedRun.name}` : "Select one run to delete"}
              type="button"
            >
              <Trash2 aria-hidden="true" /> Delete selected
            </button>
          ) : null}
          {canManage ? (
            <Link className="primary-button" href="/schedules/new">
              <Plus aria-hidden="true" /> New schedule
            </Link>
          ) : null}
        </div>
      </header>

      <FormStatus className="schedule-list-status" status={actionStatus} />

      <section aria-label="Schedule filters" className="panel schedule-filters">
        <label>
          Status
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="ALL">All statuses</option>
            {[
              "OPTIMAL",
              "FEASIBLE",
              "INFEASIBLE",
              "TIME_LIMIT_NO_SOLUTION",
              "MODEL_INVALID",
              "FAILED",
            ].map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Method
          <select value={algorithm} onChange={(event) => setAlgorithm(event.target.value)}>
            <option value="ALL">All methods</option>
            {[...new Set(visibleRuns.map((run) => run.algorithm))].sort().map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Objective
          <select value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="ALL">All objectives</option>
            {[...new Set(visibleRuns.map((run) => run.objectiveMode))].sort().map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Publication
          <select value={published} onChange={(event) => setPublished(event.target.value)}>
            <option value="ALL">Published + drafts</option>
            <option value="true">Published</option>
            <option value="false">Not published</option>
          </select>
        </label>
        <label>
          Source
          <select value={source} onChange={(event) => setSource(event.target.value)}>
            <option value="ALL">Original + recovery</option>
            <option value="ORIGINAL">Original</option>
            <option value="RECOVERY">Recovery</option>
          </select>
        </label>
        <label>
          Created on
          <input
            type="date"
            value={createdOn}
            onChange={(event) => setCreatedOn(event.target.value)}
          />
        </label>
      </section>

      <section className="panel data-table-wrap schedule-table-wrap" aria-label="Schedule runs">
        {filtered.length ? (
          <table className="data-table schedule-table">
            <thead>
              <tr>
                <th scope="col">
                  <span className="sr-only">Select</span>
                </th>
                <th scope="col">Run</th>
                <th scope="col">Method / objective</th>
                <th scope="col">Status</th>
                <th scope="col">Solve</th>
                <th scope="col">Orders</th>
                <th scope="col">On time</th>
                <th scope="col">Tardiness</th>
                <th scope="col">Overtime</th>
                <th scope="col">Source</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((run) => (
                <tr key={run.id}>
                  <td>
                    <input
                      aria-label={`Select ${run.name}`}
                      checked={selected.includes(run.id)}
                      disabled={!selected.includes(run.id) && selected.length >= 5}
                      onChange={() => toggle(run.id)}
                      type="checkbox"
                    />
                  </td>
                  <td>
                    <Link className="table-link" href={`/schedules/${run.id}`}>
                      {run.name}
                    </Link>
                    <small className="table-secondary">
                      {new Date(run.createdAt).toLocaleString()}{" "}
                      {run.isPublished ? "· Published" : "· Draft"}
                    </small>
                  </td>
                  <td>
                    {labelAlgorithm(run.algorithm)}
                    <small className="table-secondary">{labelObjective(run.objectiveMode)}</small>
                  </td>
                  <td>
                    <ScheduleStatusBadge status={run.status} />
                  </td>
                  <td>
                    {run.solveTimeMs === null || run.solveTimeMs === undefined
                      ? "—"
                      : `${(run.solveTimeMs / 1000).toFixed(2)}s`}
                  </td>
                  <td>{run.metrics?.completedOrders ?? "—"}</td>
                  <td>{formatBasisPoints(run.metrics?.onTimeRateBp)}</td>
                  <td>{formatMinutes(run.metrics?.totalTardinessMinutes)}</td>
                  <td>{formatMinutes(run.metrics?.totalExactOvertimeMinutes)}</td>
                  <td>{run.sourceScheduleRunId ? "Recovery" : "Original"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState
            description={
              visibleRuns.length
                ? "Clear or change a filter to restore results."
                : "Create a run from one or more released orders."
            }
            title={
              visibleRuns.length ? "No schedules match these filters." : "No schedule runs yet."
            }
          />
        )}
      </section>
      <p className="selection-note" aria-live="polite">
        {selected.length} of 5 schedules selected for actions.
      </p>
      {deleteTarget ? (
        <ScheduleDeleteDialog
          busy={deleting}
          onCancel={() => setDeleteTarget(null)}
          onConfirm={() => void deleteSchedule()}
          run={deleteTarget}
        />
      ) : null}
    </>
  );
}
