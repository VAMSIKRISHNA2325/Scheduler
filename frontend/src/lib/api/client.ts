import { getPublicConfig } from "@/lib/config/public";
import type { ZodType } from "zod";

import { ApiError, isApiErrorPayload } from "./errors";

type HttpMethod = "DELETE" | "GET" | "PATCH" | "POST" | "PUT";

export interface ApiRequestOptions {
  accessToken?: string;
  body?: unknown;
  idempotencyKey?: string;
  headers?: HeadersInit;
  method?: HttpMethod;
  requestId?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
}

function joinUrl(base: string, path: string): string {
  return `${base.replace(/\/$/, "")}/${path.replace(/^\//, "")}`;
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const requestId = options.requestId ?? crypto.randomUUID();
  const timeoutController = new AbortController();
  const timeout = setTimeout(() => timeoutController.abort(), options.timeoutMs ?? 30_000);
  const signal = options.signal
    ? AbortSignal.any([options.signal, timeoutController.signal])
    : timeoutController.signal;
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Request-ID", requestId);
  if (options.accessToken) headers.set("Authorization", `Bearer ${options.accessToken}`);
  if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);
  if (options.body !== undefined) headers.set("Content-Type", "application/json");

  try {
    const response = await fetch(joinUrl(getPublicConfig().apiBaseUrl, path), {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal,
      cache: "no-store",
    });
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      if (isApiErrorPayload(payload)) {
        throw new ApiError(
          payload.error.code,
          payload.error.message,
          response.status,
          payload.error.requestId ?? response.headers.get("X-Request-ID") ?? requestId,
          payload.error.details,
        );
      }
      throw new ApiError(
        "UNEXPECTED_API_RESPONSE",
        "The service returned an unexpected response.",
        response.status,
        response.headers.get("X-Request-ID") ?? requestId,
      );
    }
    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (timeoutController.signal.aborted) {
      throw new ApiError("REQUEST_TIMEOUT", "The service did not respond in time.", 0, requestId);
    }
    if (options.signal?.aborted) {
      throw new ApiError("REQUEST_CANCELLED", "The request was cancelled.", 0, requestId);
    }
    // Fetch exposes browser network and CORS failures as the same TypeError. A healthy backend
    // was previously mislabeled as unavailable when the browser blocked a real request.
    if (error instanceof TypeError) {
      throw new ApiError(
        "NETWORK_REQUEST_FAILED",
        "The browser could not reach the scheduling service.",
        0,
        requestId,
      );
    }
    throw new ApiError(
      "UNEXPECTED_CLIENT_ERROR",
      "The browser encountered an unexpected request error.",
      0,
      requestId,
    );
  } finally {
    clearTimeout(timeout);
  }
}

export async function apiRequestValidated<T>(
  path: string,
  schema: ZodType<T>,
  options: ApiRequestOptions = {},
): Promise<T> {
  const payload = await apiRequest<unknown>(path, options);
  const result = schema.safeParse(payload);
  if (!result.success) {
    throw new ApiError(
      "UNEXPECTED_API_RESPONSE",
      "The scheduling service returned data in an unexpected format.",
      502,
    );
  }
  return result.data;
}
