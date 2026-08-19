export function DiagnosticPanel({
  diagnostics,
  title,
  variant = "error",
}: {
  diagnostics: readonly string[];
  title: string;
  variant?: "error" | "warning";
}) {
  if (!diagnostics.length) return null;
  return (
    <div className={`${variant}-panel`} role={variant === "error" ? "alert" : undefined}>
      <strong>{title}</strong>
      <ul>
        {diagnostics.map((diagnostic, index) => (
          <li key={`${diagnostic}-${index}`}>{diagnostic}</li>
        ))}
      </ul>
    </div>
  );
}
