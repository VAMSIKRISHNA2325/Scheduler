"use client";

import { CircleAlert, RotateCcw } from "lucide-react";
import { useEffect } from "react";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("route_error", { digest: error.digest, name: error.name });
  }, [error]);

  return (
    <main className="centered-state" id="main-content">
      <CircleAlert aria-hidden="true" />
      <p className="section-index">Unexpected error</p>
      <h1>This page encountered an unexpected application error.</h1>
      <p>
        Retry once. If the problem continues, share the error reference with an administrator so the
        matching server log can be found.
      </p>
      {/* Next.js sanitizes production Server Component errors, so this boundary can safely show
          only the digest—not the original exception message. Expected API failures are handled
          inline before they reach this last-resort boundary. */}
      {error.digest ? (
        <small className="form-status-meta">Error reference: {error.digest}</small>
      ) : null}
      <button className="primary-button" type="button" onClick={reset}>
        <RotateCcw aria-hidden="true" /> Retry
      </button>
    </main>
  );
}
