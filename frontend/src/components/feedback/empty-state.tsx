import type { ReactNode } from "react";

export function EmptyState({
  action,
  className,
  compact = false,
  description,
  panel = false,
  title,
}: {
  action?: ReactNode;
  className?: string;
  compact?: boolean;
  description: ReactNode;
  panel?: boolean;
  title: ReactNode;
}) {
  const classes = [
    "empty-table",
    compact ? "compact-empty" : "",
    panel ? "panel" : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <div className={classes}>
      <strong>{title}</strong>
      <p>{description}</p>
      {action}
    </div>
  );
}
