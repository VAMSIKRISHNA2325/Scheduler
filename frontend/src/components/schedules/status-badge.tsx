const statuses: Record<string, { label: string; tone: string }> = {
  OPTIMAL: { label: "Optimal", tone: "success" },
  FEASIBLE: { label: "Feasible", tone: "success" },
  INFEASIBLE: { label: "Infeasible", tone: "danger" },
  TIME_LIMIT_NO_SOLUTION: { label: "No solution in time", tone: "warning" },
  MODEL_INVALID: { label: "Model invalid", tone: "danger" },
  FAILED: { label: "Failed", tone: "danger" },
  SOLVING: { label: "Solving", tone: "info" },
};

export function ScheduleStatusBadge({ status }: { status: string }) {
  const display = statuses[status] ?? { label: status.replaceAll("_", " "), tone: "neutral" };
  return (
    <span className={`schedule-status schedule-status-${display.tone}`}>
      <span aria-hidden="true" className="status-symbol" />
      {display.label}
    </span>
  );
}
