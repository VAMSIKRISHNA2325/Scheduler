import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";

import { getPublicConfig } from "@/lib/config/public";

const PUBLIC_PATHS = new Set(["/login", "/forgot-password", "/reset-password"]);

export async function updateSession(
  request: NextRequest,
  requestHeaders: Headers = new Headers(request.headers),
) {
  const { supabasePublishableKey, supabaseUrl } = getPublicConfig();
  const path = request.nextUrl.pathname;
  if (!supabaseUrl || !supabasePublishableKey) {
    if (
      PUBLIC_PATHS.has(request.nextUrl.pathname) ||
      request.nextUrl.pathname.startsWith("/auth/")
    ) {
      return NextResponse.next({ request: { headers: requestHeaders } });
    }
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.searchParams.set("configuration", "missing");
    return NextResponse.redirect(url);
  }
  if (path.startsWith("/auth/")) {
    return NextResponse.next({ request: { headers: requestHeaders } });
  }

  let response = NextResponse.next({ request: { headers: requestHeaders } });
  const supabase = createServerClient(supabaseUrl, supabasePublishableKey, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request: { headers: requestHeaders } });
        cookiesToSet.forEach(({ name, options, value }) => {
          response.cookies.set(name, value, options);
        });
      },
    },
  });

  const { data } = await supabase.auth.getClaims();
  if (!data?.claims && !PUBLIC_PATHS.has(path)) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.searchParams.set("next", `${path}${request.nextUrl.search}`);
    return NextResponse.redirect(url);
  }
  if (data?.claims && path === "/login") {
    const url = request.nextUrl.clone();
    url.pathname = "/diagnostic";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return response;
}
