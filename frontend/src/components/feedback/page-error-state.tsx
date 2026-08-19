"use client";

import { CircleAlert, RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { type ReactNode, useTransition } from "react";

import type { FailureDescription } from "@/lib/api/failure";

function FailureMetadata({ failure }: { failure: FailureDescription }) {
  const values = [
    failure.code ? `Code: ${failure.code}` : null,
    failure.requestId ? `Request ID: ${failure.requestId}` : null,
  ].filter((value): value is string => Boolean(value));
  return values.length ? <small className="form-status-meta">{values.join(" · ")}</small> : null;
}

export function PageErrorState({
  children,
  failure,
  variant,
}: {
  children?: ReactNode;
  failure: FailureDescription;
  variant: "page" | "panel";
}) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const retry = failure.retryable ? (
    <button
      className={variant === "page" ? "primary-button" : "secondary-button"}
      disabled={isPending}
      onClick={() => startTransition(() => router.refresh())}
      type="button"
    >
      <RefreshCw aria-hidden="true" /> {isPending ? "Retrying…" : "Retry"}
    </button>
  ) : null;

  if (variant === "panel") {
    return (
      <section className="status-guidance" role="alert">
        <div>
          <strong>{failure.title}</strong>
          <p>{failure.explanation}</p>
          <p>{failure.action}</p>
          {failure.diagnostics.length ? (
            <ul>
              {failure.diagnostics.map((diagnostic, index) => (
                <li key={`${diagnostic}-${index}`}>{diagnostic}</li>
              ))}
            </ul>
          ) : null}
          <FailureMetadata failure={failure} />
        </div>
        {retry}
        {children}
      </section>
    );
  }

  return (
    <section className="centered-state" role="alert">
      <CircleAlert aria-hidden="true" />
      <p className="section-index">Request could not be completed</p>
      <h1>{failure.title}</h1>
      <p>{failure.explanation}</p>
      <p>{failure.action}</p>
      {failure.diagnostics.length ? (
        <ul>
          {failure.diagnostics.map((diagnostic, index) => (
            <li key={`${diagnostic}-${index}`}>{diagnostic}</li>
          ))}
        </ul>
      ) : null}
      <FailureMetadata failure={failure} />
      {retry}
      {children}
    </section>
  );
}
