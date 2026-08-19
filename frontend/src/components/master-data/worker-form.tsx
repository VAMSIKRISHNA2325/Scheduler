"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { UserPlus } from "lucide-react";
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
  calendarId: z.string().uuid(),
  code: z
    .string()
    .min(1)
    .max(32)
    .regex(/^[A-Z0-9][A-Z0-9._/-]*$/),
  displayName: z.string().min(1).max(120),
  ergonomicExposureLimit: z.number().int().positive(),
  hourlyCostRupees: z.number().min(0),
  maxOvertimeMinutes: z.number().int().min(0).max(1440),
  regularCapacityMinutes: z.number().int().positive().max(1440),
});
type Values = z.infer<typeof schema>;

export function WorkerForm({
  calendars,
  canEdit,
  factoryId,
  skills,
}: {
  calendars: ResourceItem[];
  canEdit: boolean;
  factoryId: string;
  skills: ResourceItem[];
}) {
  const router = useRouter();
  const [skillLevels, setSkillLevels] = useState<Record<string, number>>({});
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
      displayName: "",
      ergonomicExposureLimit: 900,
      hourlyCostRupees: 0,
      maxOvertimeMinutes: 60,
      regularCapacityMinutes: 420,
    },
    resolver: zodResolver(schema),
  });

  async function submit(values: Values) {
    setStatus(null);
    if (!Object.keys(skillLevels).length) {
      setStatus({ error: true, text: "Assign at least one scheduling skill." });
      return;
    }
    try {
      const { hourlyCostRupees, ...worker } = values;
      await apiRequestWithSession(`factories/${factoryId}/workers`, {
        body: {
          ...worker,
          hourlyCostPaise: Math.round(hourlyCostRupees * 100),
          skills: Object.entries(skillLevels).map(([skillId, level]) => ({ level, skillId })),
        },
        method: "POST",
      });
      reset();
      setSkillLevels({});
      setStatus({ error: false, text: "Worker and skill qualifications created atomically." });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Worker"));
    }
  }

  if (!canEdit) return <aside className="panel form-panel">Viewer access is read-only.</aside>;
  return (
    <aside className="panel form-panel" aria-labelledby="worker-form-title">
      <h2 id="worker-form-title">Add worker</h2>
      <p>Use an anonymised display label. Exposure is a planning index, not a medical measure.</p>
      <form className="resource-form" onSubmit={handleSubmit(submit)} noValidate>
        <div className="form-grid">
          <div className="form-field">
            <label htmlFor="worker-code">Worker code</label>
            <input
              id="worker-code"
              aria-invalid={Boolean(errors.code)}
              {...register("code", {
                onChange: (event) => (event.target.value = event.target.value.toUpperCase()),
              })}
            />
            {errors.code ? <p className="field-error">Use an uppercase operational code.</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="worker-name">Display name</label>
            <input
              id="worker-name"
              aria-invalid={Boolean(errors.displayName)}
              {...register("displayName")}
            />
            {errors.displayName ? <p className="field-error">Enter a display name.</p> : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="worker-calendar">Calendar</label>
            <select
              aria-invalid={Boolean(errors.calendarId)}
              id="worker-calendar"
              {...register("calendarId")}
            >
              <option value="">Choose a calendar</option>
              {calendars
                .filter((item) => item.active)
                .map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
            </select>
            {errors.calendarId ? <p className="field-error">Choose a calendar.</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="worker-capacity">Regular minutes / day</label>
            <input
              id="worker-capacity"
              min="1"
              type="number"
              {...register("regularCapacityMinutes", { valueAsNumber: true })}
            />
            {errors.regularCapacityMinutes ? (
              <p className="field-error">Enter 1–1,440 regular minutes.</p>
            ) : null}
          </div>
          <div className="form-field">
            <label htmlFor="worker-overtime">Max overtime / day</label>
            <input
              id="worker-overtime"
              min="0"
              type="number"
              {...register("maxOvertimeMinutes", { valueAsNumber: true })}
            />
            {errors.maxOvertimeMinutes ? (
              <p className="field-error">Enter 0–1,440 overtime minutes.</p>
            ) : null}
          </div>
          <div className="form-field">
            <label htmlFor="worker-exposure">Exposure index limit / day</label>
            <input
              id="worker-exposure"
              min="1"
              type="number"
              {...register("ergonomicExposureLimit", { valueAsNumber: true })}
            />
            {errors.ergonomicExposureLimit ? (
              <p className="field-error">Enter a positive exposure-index limit.</p>
            ) : null}
          </div>
          <div className="form-field">
            <label htmlFor="worker-cost">INR / hour</label>
            <input
              id="worker-cost"
              min="0"
              step="0.01"
              type="number"
              {...register("hourlyCostRupees", { valueAsNumber: true })}
            />
            {errors.hourlyCostRupees ? (
              <p className="field-error">Enter a non-negative hourly cost.</p>
            ) : null}
          </div>
        </div>
        <fieldset className="form-field">
          <legend>Skill levels</legend>
          {skills
            .filter((item) => item.active)
            .map((skill) => (
              <label className="checkbox-row" key={skill.id}>
                <input
                  checked={skill.id in skillLevels}
                  onChange={(event) =>
                    setSkillLevels((current) => {
                      const next = { ...current };
                      if (event.target.checked) next[skill.id] = 1;
                      else delete next[skill.id];
                      return next;
                    })
                  }
                  type="checkbox"
                />
                {skill.code}
                <select
                  aria-label={`${skill.name} level`}
                  disabled={!(skill.id in skillLevels)}
                  onChange={(event) =>
                    setSkillLevels((current) => ({
                      ...current,
                      [skill.id]: Number(event.target.value),
                    }))
                  }
                  value={skillLevels[skill.id] ?? 1}
                >
                  {[1, 2, 3, 4, 5].map((level) => (
                    <option key={level} value={level}>
                      Level {level}
                    </option>
                  ))}
                </select>
              </label>
            ))}
        </fieldset>
        <label className="checkbox-row">
          <input type="checkbox" {...register("active")} /> Active for scheduling
        </label>
        <FormStatus status={status} />
        <button
          className="action-button"
          disabled={isSubmitting || !calendars.length || !skills.length}
          type="submit"
        >
          <UserPlus aria-hidden="true" /> {isSubmitting ? "Saving…" : "Create worker"}
        </button>
      </form>
    </aside>
  );
}
