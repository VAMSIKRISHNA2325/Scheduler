"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CalendarPlus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { FormStatus } from "@/components/feedback/form-status";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";

const days = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;
const segment = z
  .object({
    enabled: z.boolean(),
    end: z.string(),
    kind: z.enum(["REGULAR", "OVERTIME"]),
    start: z.string(),
  })
  .refine((value) => !value.enabled || value.start < value.end, {
    message: "End must be after start.",
  });
const schema = z.object({
  active: z.boolean(),
  days: z.record(z.enum(days), segment),
  name: z.string().min(1, "Enter a calendar name.").max(120),
  timezone: z.string().min(1),
});
type Values = z.infer<typeof schema>;

const defaultDays = Object.fromEntries(
  days.map((day) => [
    day,
    {
      enabled: day !== "sunday",
      end: day === "saturday" ? "13:00" : "17:00",
      kind: "REGULAR",
      start: "08:00",
    },
  ]),
) as Values["days"];

export function CalendarForm({ factoryId, canEdit }: { factoryId: string; canEdit: boolean }) {
  const router = useRouter();
  const [status, setStatus] = useState<FormStatusValue | null>(null);
  const {
    control,
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
    reset,
  } = useForm<Values>({
    defaultValues: { active: true, days: defaultDays, name: "", timezone: "Asia/Kolkata" },
    resolver: zodResolver(schema),
  });
  const previewDays = useWatch({ control, name: "days" });

  async function submit(values: Values) {
    setStatus(null);
    const weeklyPattern = Object.fromEntries(
      days.map((day) => {
        const item = values.days[day];
        return [day, item.enabled ? [{ end: item.end, kind: item.kind, start: item.start }] : []];
      }),
    );
    try {
      await apiRequestWithSession(`factories/${factoryId}/calendars`, {
        body: {
          active: values.active,
          name: values.name,
          timezone: values.timezone,
          weeklyPattern,
        },
        method: "POST",
      });
      reset();
      setStatus({ error: false, text: "Calendar created with half-open local-time segments." });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Calendar"));
    }
  }

  if (!canEdit)
    return (
      <aside className="panel form-panel calendar-create-panel">Viewer access is read-only.</aside>
    );
  return (
    <aside className="panel form-panel calendar-create-panel" aria-labelledby="calendar-form-title">
      <h2 id="calendar-form-title">Create weekly calendar</h2>
      <p>Segments use local factory time and half-open intervals. Add exceptions after saving.</p>
      <form
        className="resource-form calendar-resource-form"
        onSubmit={handleSubmit(submit)}
        noValidate
      >
        <div className="form-field calendar-name-field">
          <label htmlFor="calendar-name">Name</label>
          <input id="calendar-name" aria-invalid={Boolean(errors.name)} {...register("name")} />
          {errors.name ? <p className="field-error">{errors.name.message}</p> : null}
        </div>
        <div className="form-field calendar-timezone-field">
          <label htmlFor="calendar-timezone">IANA timezone</label>
          <input id="calendar-timezone" {...register("timezone")} />
        </div>
        <fieldset className="form-field calendar-week-editor">
          <legend>Weekly segments</legend>
          {days.map((day) => (
            <div className="day-editor" key={day}>
              <label className="checkbox-row day-editor-day">
                <input type="checkbox" {...register(`days.${day}.enabled`)} /> {day}
              </label>
              <div className="day-editor-control day-editor-start">
                <label htmlFor={`${day}-start`}>Start</label>
                <input
                  id={`${day}-start`}
                  aria-label={`${day} start`}
                  type="time"
                  {...register(`days.${day}.start`)}
                />
              </div>
              <div className="day-editor-control day-editor-end">
                <label htmlFor={`${day}-end`}>End</label>
                <input
                  id={`${day}-end`}
                  aria-label={`${day} end`}
                  type="time"
                  {...register(`days.${day}.end`)}
                />
              </div>
              <div className="day-editor-control day-editor-kind">
                <label htmlFor={`${day}-kind`}>Type</label>
                <select
                  id={`${day}-kind`}
                  aria-label={`${day} segment kind`}
                  {...register(`days.${day}.kind`)}
                >
                  <option value="REGULAR">Regular</option>
                  <option value="OVERTIME">Overtime</option>
                </select>
              </div>
            </div>
          ))}
          {errors.days ? (
            <p className="field-error">Check that every enabled segment ends after it starts.</p>
          ) : null}
        </fieldset>
        <div className="calendar-preview" aria-live="polite">
          <strong>Weekly preview</strong>
          <ul>
            {days.map((day) => {
              const item = previewDays[day];
              return (
                <li key={day}>
                  <span>{day.slice(0, 3)}</span>
                  {item.enabled
                    ? `${item.start}–${item.end} · ${item.kind.toLowerCase()}`
                    : "closed"}
                </li>
              );
            })}
          </ul>
        </div>
        <label className="checkbox-row calendar-active-field">
          <input type="checkbox" {...register("active")} /> Active for resource assignment
        </label>
        <FormStatus className="calendar-form-status" status={status} />
        <button
          className="action-button calendar-submit-button"
          disabled={isSubmitting}
          type="submit"
        >
          <CalendarPlus aria-hidden="true" /> {isSubmitting ? "Saving…" : "Create calendar"}
        </button>
      </form>
    </aside>
  );
}
