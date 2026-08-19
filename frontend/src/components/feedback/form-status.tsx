import type { FormStatusValue } from "@/lib/api/failure";

export function FormStatus({
  className,
  status,
}: {
  className?: string;
  status: FormStatusValue | null;
}) {
  if (!status) return null;
  const classes = ["form-status", status.error ? "form-status-error" : "", className ?? ""]
    .filter(Boolean)
    .join(" ");
  const metadata = [
    status.code ? `Code: ${status.code}` : null,
    status.requestId ? `Request ID: ${status.requestId}` : null,
  ].filter((value): value is string => Boolean(value));
  return (
    <div className={classes} role={status.error ? "alert" : "status"}>
      {status.text}
      {metadata.length ? <small className="form-status-meta">{metadata.join(" · ")}</small> : null}
    </div>
  );
}
