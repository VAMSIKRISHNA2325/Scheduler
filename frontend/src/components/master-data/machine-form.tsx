"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Save } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormStatus } from "@/components/feedback/form-status";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";
import type { ResourceItem } from "@/lib/app-context";

const schema = z.object({
  active: z.boolean(),
  calendarId: z.string().uuid("Choose a calendar."),
  code: z
    .string()
    .min(1)
    .max(32)
    .regex(/^[A-Z0-9][A-Z0-9._/-]*$/),
  defaultSetupMinutes: z.number().int().min(0),
  hourlyCostRupees: z.number().min(0),
  machineType: z.string().min(1).max(80),
  name: z.string().min(1).max(120),
  notes: z.string().max(2000).optional(),
});
type Values = z.infer<typeof schema>;

export function MachineForm({
  calendars,
  canEdit,
  factoryId,
}: {
  calendars: ResourceItem[];
  canEdit: boolean;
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
      active: true,
      calendarId: calendars[0]?.id ?? "",
      code: "",
      defaultSetupMinutes: 0,
      hourlyCostRupees: 0,
      machineType: "",
      name: "",
      notes: "",
    },
    resolver: zodResolver(schema),
  });

  async function submit(values: Values) {
    setStatus(null);
    try {
      await apiRequestWithSession(`factories/${factoryId}/machines`, {
        body: {
          active: values.active,
          calendarId: values.calendarId,
          code: values.code,
          defaultSetupMinutes: values.defaultSetupMinutes,
          hourlyCostPaise: Math.round(values.hourlyCostRupees * 100),
          machineType: values.machineType.toUpperCase(),
          name: values.name,
          notes: values.notes || null,
        },
        method: "POST",
      });
      reset();
      setStatus({ error: false, text: "Machine created." });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Machine"));
    }
  }

  if (!canEdit) return <aside className="panel form-panel">Viewer access is read-only.</aside>;
  return (
    <aside className="panel form-panel" aria-labelledby="machine-form-title">
      <h2 id="machine-form-title">Add machine</h2>
      <p>Costs are entered as INR/hour and sent to the backend as integer paise.</p>
      <form className="resource-form" onSubmit={handleSubmit(submit)} noValidate>
        <div className="form-grid">
          <div className="form-field">
            <label htmlFor="machine-code">Machine code</label>
            <input
              id="machine-code"
              aria-invalid={Boolean(errors.code)}
              {...register("code", {
                onChange: (event) => (event.target.value = event.target.value.toUpperCase()),
              })}
            />
            {errors.code ? <p className="field-error">Use an uppercase operational code.</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="machine-type">Type</label>
            <input
              id="machine-type"
              aria-invalid={Boolean(errors.machineType)}
              {...register("machineType")}
            />
            {errors.machineType ? <p className="field-error">Enter a machine type.</p> : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="machine-name">Name</label>
            <input id="machine-name" aria-invalid={Boolean(errors.name)} {...register("name")} />
            {errors.name ? <p className="field-error">Enter a machine name.</p> : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="machine-calendar">Calendar</label>
            <select
              id="machine-calendar"
              aria-invalid={Boolean(errors.calendarId)}
              {...register("calendarId")}
            >
              <option value="">Choose a calendar</option>
              {calendars
                .filter((item) => item.active)
                .map((calendar) => (
                  <option key={calendar.id} value={calendar.id}>
                    {calendar.name}
                  </option>
                ))}
            </select>
            {errors.calendarId ? <p className="field-error">{errors.calendarId.message}</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="machine-cost">INR / hour</label>
            <input
              id="machine-cost"
              min="0"
              step="0.01"
              type="number"
              {...register("hourlyCostRupees", { valueAsNumber: true })}
            />
            {errors.hourlyCostRupees ? (
              <p className="field-error">Enter a non-negative hourly cost.</p>
            ) : null}
          </div>
          <div className="form-field">
            <label htmlFor="machine-setup">Default setup minutes</label>
            <input
              id="machine-setup"
              min="0"
              type="number"
              {...register("defaultSetupMinutes", { valueAsNumber: true })}
            />
            {errors.defaultSetupMinutes ? (
              <p className="field-error">Enter zero or more setup minutes.</p>
            ) : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="machine-notes">Notes</label>
            <textarea id="machine-notes" {...register("notes")} />
          </div>
        </div>
        <label className="checkbox-row">
          <input type="checkbox" {...register("active")} /> Active for routing
        </label>
        <FormStatus status={status} />
        <button
          className="action-button"
          disabled={isSubmitting || calendars.length === 0}
          type="submit"
        >
          <Save aria-hidden="true" /> {isSubmitting ? "Saving…" : "Create machine"}
        </button>
      </form>
    </aside>
  );
}
