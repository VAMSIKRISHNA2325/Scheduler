"use client";

import { createClient } from "@/lib/supabase/browser";
import { getPublicConfig } from "@/lib/config/public";

import { apiRequest, type ApiRequestOptions } from "./client";
import { ApiError } from "./errors";

export async function apiRequestWithSession<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const supabase = createClient();
  const session = await supabase.auth.getSession();
  let accessToken = session.data.session?.access_token;
  if (session.error || !accessToken) {
    const refreshed = await supabase.auth.refreshSession();
    accessToken = refreshed.data.session?.access_token;
    if (refreshed.error || !accessToken) throw sessionExpired();
  }
  try {
    return await apiRequest<T>(path, { ...options, accessToken });
  } catch (error) {
    const method = options.method ?? "GET";
    if (!(error instanceof ApiError) || error.status !== 401 || method !== "GET") throw error;
    const refreshed = await supabase.auth.refreshSession();
    const refreshedToken = refreshed.data.session?.access_token;
    if (refreshed.error || !refreshedToken) throw sessionExpired();
    return apiRequest<T>(path, { ...options, accessToken: refreshedToken });
  }
}

function sessionExpired(): ApiError {
  return new ApiError("SESSION_EXPIRED", "Your session has expired. Sign in again.", 401);
}

export async function apiDownloadWithSession(path: string): Promise<Blob> {
  const supabase = createClient();
  const session = await supabase.auth.getSession();
  let accessToken = session.data.session?.access_token;
  if (session.error || !accessToken) {
    const refreshed = await supabase.auth.refreshSession();
    accessToken = refreshed.data.session?.access_token;
    if (refreshed.error || !accessToken) throw sessionExpired();
  }
  const base = getPublicConfig().apiBaseUrl.replace(/\/$/, "");
  const url = `${base}/${path.replace(/^\//, "")}`;
  let response = await fetch(url, { headers: { Authorization: `Bearer ${accessToken}` } });
  if (response.status === 401) {
    const refreshed = await supabase.auth.refreshSession();
    const refreshedToken = refreshed.data.session?.access_token;
    if (refreshed.error || !refreshedToken) throw sessionExpired();
    response = await fetch(url, { headers: { Authorization: `Bearer ${refreshedToken}` } });
  }
  if (!response.ok) {
    throw new ApiError("DOWNLOAD_FAILED", "The file could not be downloaded.", response.status);
  }
  return response.blob();
}
