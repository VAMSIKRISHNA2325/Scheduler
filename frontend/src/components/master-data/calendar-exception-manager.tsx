"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CalendarClock } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { EmptyState } from "@/components/feedback/empty-state";
import { FormStatus } from "@/components/feedback/form-status";
import type { components } from "@/lib/api/generated/schema";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";
import type { ResourceItem } from "@/lib/app-context";

const schema = z
  .object({
    action: z.enum(["BLOCK", "ADD_REGULAR", "ADD_OVERTIME"]),
    calendarId: z.string().uuid("Choose a calendar."),
    endAt: z.string().min(1, "Choose an end time."),
    note: z.string().max(2000).optional(),
    reasonCode: z.string().max(64).optional(),
    startAt: z.string().min(1, "Choose a start time."),
  })
  .refine((value) => new Date(value.endAt) > new Date(value.startAt), {
    message: "End must be after start.",
    path: ["endAt"],
  });
type Values = z.infer<typeof schema>;
type CalendarException = components["schemas"]["CalendarExceptionDetail"];

function localDefault(hours: number): string {
  const value = new Date(Date.now() + hours * 60 * 60 * 1000);
  value.setMinutes(value.getMinutes() - value.getTimezoneOffset());
  return value.toISOString().slice(0, 16);
}

export function CalendarExceptionManager({
  calendars,
  canEdit,
  exceptions,
  factoryId,
}: {
  calendars: ResourceItem[];
  canEdit: boolean;
  exceptions: CalendarException[];
  factoryId: string;
}) {
  const router = useRouter();
  const [status, setStatus] = useState<FormStatusValue | null>(null);
  const {
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
    reset,
  } = useForm<Values>({
    defaultValues: {
      action: "BLOCK",
      calendarId: calendars[0]?.id ?? "",
      endAt: localDefault(9),
      note: "",
      reasonCode: "",
      startAt: localDefault(8),
    },
    resolver: zodResolver(schema),
  });
  const names = new Map(calendars.map((calendar) => [calendar.id, calendar.name]));

  async function submit(values: Values) {
    setStatus(null);
    try {
      await apiRequestWithSession(
        `factories/${factoryId}/calendars/${values.calendarId}/exceptions`,
        {
          body: {
            action: values.action,
            endAt: new Date(values.endAt).toISOString(),
            note: values.note || null,
            reasonCode: values.reasonCode || null,
            startAt: new Date(values.startAt).toISOString(),
          },
          method: "POST",
        },
      );
      reset();
      setStatus({ error: false, text: "Calendar exception saved as a half-open UTC interval." });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Calendar exception"));
    }
  }

  return (
    <section className="panel form-panel form-panel-wide" aria-labelledby="exceptions-title">
      <div className="panel-heading">
        <div>
          <p className="page-kicker">Overrides</p>
          <h2 id="exceptions-title">Calendar exceptions</h2>
        </div>
        <span className="data-chip">{exceptions.length} intervals</span>
      </div>
      {canEdit ? (
        <form className="resource-form" onSubmit={handleSubmit(submit)} noValidate>
          <div className="form-grid form-grid-four">
            <div className="form-field">
              <label htmlFor="exception-calendar">Calendar</label>
              <select id="exception-calendar" {...register("calendarId")}>
                <option value="">Choose a calendar</option>
                {calendars.map((calendar) => (
                  <option key={calendar.id} value={calendar.id}>
                    {calendar.name}
                  </option>
                ))}
              </select>
              {errors.calendarId ? (
                <p className="field-error">{errors.calendarId.message}</p>
              ) : null}
            </div>
            <div className="form-field">
              <label htmlFor="exception-action">Action</label>
              <select id="exception-action" {...register("action")}>
                <option value="BLOCK">Block availability</option>
                <option value="ADD_REGULAR">Add regular time</option>
                <option value="ADD_OVERTIME">Add overtime</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="exception-start">Start</label>
              <input id="exception-start" type="datetime-local" {...register("startAt")} />
            </div>
            <div className="form-field">
              <label htmlFor="exception-end">End</label>
              <input
                aria-invalid={Boolean(errors.endAt)}
                id="exception-end"
                type="datetime-local"
                {...register("endAt")}
              />
              {errors.endAt ? <p className="field-error">{errors.endAt.message}</p> : null}
            </div>
            <div className="form-field">
              <label htmlFor="exception-reason">Reason code</label>
              <input id="exception-reason" placeholder="MAINTENANCE" {...register("reasonCode")} />
            </div>
            <div className="form-field form-field-wide">
              <label htmlFor="exception-note">Note</label>
              <input id="exception-note" {...register("note")} />
            </div>
          </div>
          <FormStatus status={status} />
          <button
            className="action-button"
            disabled={isSubmitting || !calendars.length}
            type="submit"
          >
            <CalendarClock aria-hidden="true" /> {isSubmitting ? "Saving…" : "Add exception"}
          </button>
        </form>
      ) : (
        <p>Viewer access is read-only.</p>
      )}
      {exceptions.length ? (
        <div className="data-table-wrap nested-table">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Calendar</th>
                <th scope="col">Action</th>
                <th scope="col">Start (UTC)</th>
                <th scope="col">End (UTC)</th>
                <th scope="col">Reason</th>
              </tr>
            </thead>
            <tbody>
              {exceptions.map((item) => (
                <tr key={item.id}>
                  <td>{names.get(item.calendarId) ?? "Unknown"}</td>
                  <td>{item.action.replaceAll("_", " ")}</td>
                  <td>{new Date(item.startAt).toISOString().slice(0, 16)}</td>
                  <td>{new Date(item.endAt).toISOString().slice(0, 16)}</td>
                  <td>{item.reasonCode ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState
          compact
          description="Weekly availability applies without overrides."
          title="No calendar exceptions."
        />
      )}
    </section>
  );
}
