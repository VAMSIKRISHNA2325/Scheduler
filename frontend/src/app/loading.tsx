"use client";

import { usePathname } from "next/navigation";

import {
  AuthenticatedBootstrapLoading,
  AuthenticationLoading,
} from "@/components/feedback/loading-layouts";

const authenticationRoutes = ["/access-pending", "/forgot-password", "/login", "/reset-password"];

function isAuthenticationRoute(pathname: string): boolean {
  return (
    pathname.startsWith("/auth/") ||
    authenticationRoutes.some((route) => pathname === route || pathname.startsWith(`${route}/`))
  );
}

export default function Loading() {
  const pathname = usePathname();
  return isAuthenticationRoute(pathname) ? (
    <AuthenticationLoading />
  ) : (
    <AuthenticatedBootstrapLoading />
  );
}
