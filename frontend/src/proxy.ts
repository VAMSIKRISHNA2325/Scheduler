import type { NextRequest } from "next/server";

import { getPublicConfig } from "@/lib/config/public";
import { buildContentSecurityPolicy } from "@/lib/security/csp";
import { updateSession } from "@/lib/supabase/proxy";

export async function proxy(request: NextRequest) {
  const nonce = crypto.randomUUID().replaceAll("-", "");
  const config = getPublicConfig();
  const policy = buildContentSecurityPolicy({
    allowDevelopmentEval: process.env.NODE_ENV === "development",
    apiBaseUrl: config.apiBaseUrl,
    nonce,
    supabaseUrl: config.supabaseUrl ?? "",
  });
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("Content-Security-Policy", policy);
  requestHeaders.set("x-nonce", nonce);
  const response = await updateSession(request, requestHeaders);
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: ["/((?!_next/|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
