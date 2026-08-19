function origin(value: string): string | null {
  try {
    return new URL(value).origin;
  } catch {
    return null;
  }
}

export function buildContentSecurityPolicy({
  allowDevelopmentEval = false,
  apiBaseUrl,
  nonce,
  supabaseUrl,
}: {
  allowDevelopmentEval?: boolean;
  apiBaseUrl: string;
  nonce: string;
  supabaseUrl: string;
}): string {
  const apiOrigin = origin(apiBaseUrl);
  const authOrigin = origin(supabaseUrl);
  const websocketOrigin = authOrigin?.replace(/^http/, "ws") ?? null;
  const connectSources = ["'self'", apiOrigin, authOrigin, websocketOrigin].filter(
    (value, index, values): value is string => Boolean(value) && values.indexOf(value) === index,
  );
  const scriptSources = ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'"];
  if (allowDevelopmentEval) scriptSources.push("'unsafe-eval'");
  return [
    "default-src 'self'",
    `script-src ${scriptSources.join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src ${connectSources.join(" ")}`,
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}
