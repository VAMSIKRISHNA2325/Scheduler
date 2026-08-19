import { type NextRequest, NextResponse } from "next/server";

import { sanitizeReturnPath } from "@/lib/auth/return-path";
import { createClient } from "@/lib/supabase/server";

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  const next = sanitizeReturnPath(request.nextUrl.searchParams.get("next"));
  if (code) {
    const supabase = await createClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) return NextResponse.redirect(new URL(next, request.url));
  }
  // A failed exchange on the way to /reset-password means an expired or already-used
  // recovery link; send the visitor to request a new one instead of the generic login
  // failure message, without exposing the raw token or Supabase error in the URL.
  if (next === "/reset-password") {
    return NextResponse.redirect(new URL("/forgot-password?error=expired", request.url));
  }
  return NextResponse.redirect(new URL("/login?callback=failed", request.url));
}
