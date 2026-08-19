import { ApiError } from "./errors";

const UUID_PATTERN = /\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b/gi;

export function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

export function humaniseIdentifiers(
  text: string,
  lookup: Readonly<Record<string, string>> = {},
): string {
  return text.replace(
    UUID_PATTERN,
    (identifier) => lookup[identifier] ?? `${identifier.slice(0, 8)}…`,
  );
}

function diagnosticLookup(details: Record<string, unknown> | null): Record<string, string> {
  if (!details) return {};
  const lookup: Record<string, string> = {};
  for (const [idKey, codeKey] of [
    ["orderId", "orderCode"],
    ["operationId", "operationCode"],
    ["machineId", "machineCode"],
    ["workerId", "workerCode"],
  ] as const) {
    const identifier = details[idKey];
    const code = details[codeKey];
    if (typeof identifier === "string" && typeof code === "string") lookup[identifier] = code;
  }
  return lookup;
}

export function displayDiagnostic(
  value: unknown,
  identifierLookup: Readonly<Record<string, string>> = {},
): string {
  const record = asRecord(value);
  if (!record) {
    if (typeof value === "string") return humaniseIdentifiers(value, identifierLookup);
    return JSON.stringify(value) ?? String(value);
  }

  const details = asRecord(record.details);
  const lookup = { ...identifierLookup, ...diagnosticLookup(details) };
  const businessCode = [
    details?.orderCode,
    details?.operationCode,
    details?.machineCode,
    details?.workerCode,
  ].find((candidate): candidate is string => typeof candidate === "string");
  const code = typeof record.code === "string" ? record.code.replaceAll("_", " ") : null;
  const message =
    typeof record.message === "string" ? humaniseIdentifiers(record.message, lookup) : null;
  const labelledMessage =
    businessCode && message && !message.includes(businessCode)
      ? `${businessCode} — ${message}`
      : (message ?? businessCode ?? null);
  return [code, labelledMessage].filter(Boolean).join(": ") || JSON.stringify(record);
}

export function extractDiagnostics(
  error: unknown,
  identifierLookup: Readonly<Record<string, string>> = {},
): string[] {
  if (!(error instanceof ApiError)) return [];
  const details = asRecord(error.details);
  const diagnostics = details?.diagnostics;
  return Array.isArray(diagnostics) && diagnostics.length > 0
    ? diagnostics.map((diagnostic) => displayDiagnostic(diagnostic, identifierLookup))
    : [
        humaniseIdentifiers(error.message, {
          ...identifierLookup,
          ...diagnosticLookup(details),
        }),
      ];
}
