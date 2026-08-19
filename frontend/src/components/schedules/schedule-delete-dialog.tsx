"use client";

import { TriangleAlert } from "lucide-react";
import { useEffect, useRef } from "react";

import type { ScheduleRun } from "./schedule-model";

export function ScheduleDeleteDialog({
  busy,
  onCancel,
  onConfirm,
  run,
}: {
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
  run: ScheduleRun;
}) {
  const cancelButton = useRef<HTMLButtonElement>(null);
  const confirmButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    cancelButton.current?.focus();

    return () => {
      document.body.style.overflow = previousOverflow;
      previouslyFocused?.focus();
    };
  }, []);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !busy) {
        event.preventDefault();
        onCancel();
        return;
      }
      if (event.key !== "Tab") return;
      const first = cancelButton.current;
      const last = confirmButton.current;
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [busy, onCancel]);

  return (
    <div className="confirmation-backdrop">
      <section
        aria-describedby="schedule-delete-description"
        aria-labelledby="schedule-delete-title"
        aria-modal="true"
        className="confirmation-dialog"
        role="alertdialog"
      >
        <span className="confirmation-dialog-icon" aria-hidden="true">
          <TriangleAlert />
        </span>
        <div>
          <p className="page-kicker">Admin action</p>
          <h2 id="schedule-delete-title">Delete this schedule?</h2>
          <p id="schedule-delete-description">
            <strong>{run.name}</strong> will be removed from active schedule views
            {run.isPublished ? " and unpublished" : ""}. Its immutable solver results, metrics, and
            audit evidence will remain archived for reproducibility.
          </p>
        </div>
        <div className="confirmation-dialog-actions">
          <button
            className="secondary-button"
            disabled={busy}
            onClick={onCancel}
            ref={cancelButton}
            type="button"
          >
            Cancel
          </button>
          <button
            className="danger-button danger-button-solid"
            disabled={busy}
            onClick={onConfirm}
            ref={confirmButton}
            type="button"
          >
            {busy ? "Deleting…" : "Delete schedule"}
          </button>
        </div>
      </section>
    </div>
  );
}
