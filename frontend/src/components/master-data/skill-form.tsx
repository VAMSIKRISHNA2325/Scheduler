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

const schema = z.object({
  active: z.boolean(),
  code: z
    .string()
    .min(1, "Enter a skill code.")
    .max(32)
    .regex(/^[A-Z0-9][A-Z0-9._/-]*$/, "Use uppercase letters, numbers and . _ / - only."),
  description: z.string().max(2000).optional(),
  name: z.string().min(1, "Enter a skill name.").max(120),
});
type Values = z.infer<typeof schema>;

export function SkillForm({ factoryId, canEdit }: { factoryId: string; canEdit: boolean }) {
  const router = useRouter();
  const [status, setStatus] = useState<FormStatusValue | null>(null);
  const {
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
    reset,
  } = useForm<Values>({
    defaultValues: { active: true, code: "", description: "", name: "" },
    resolver: zodResolver(schema),
  });

  async function submit(values: Values) {
    setStatus(null);
    try {
      await apiRequestWithSession(`factories/${factoryId}/skills`, {
        body: values,
        method: "POST",
      });
      reset();
      setStatus({ error: false, text: "Skill created. The table has been refreshed." });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Skill"));
    }
  }

  return (
    <aside className="panel form-panel" aria-labelledby="skill-form-title">
      <h2 id="skill-form-title">Add skill</h2>
      <p>Use operational capability labels only; avoid unnecessary worker personal information.</p>
      {canEdit ? (
        <form className="resource-form" onSubmit={handleSubmit(submit)} noValidate>
          <div className="form-field">
            <label htmlFor="skill-code">Code</label>
            <input
              id="skill-code"
              aria-describedby={errors.code ? "skill-code-error" : undefined}
              aria-invalid={Boolean(errors.code)}
              {...register("code", {
                onChange: (event) => (event.target.value = event.target.value.toUpperCase()),
              })}
            />
            {errors.code ? (
              <p className="field-error" id="skill-code-error">
                {errors.code.message}
              </p>
            ) : null}
          </div>
          <div className="form-field">
            <label htmlFor="skill-name">Name</label>
            <input id="skill-name" aria-invalid={Boolean(errors.name)} {...register("name")} />
            {errors.name ? <p className="field-error">{errors.name.message}</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="skill-description">Description</label>
            <textarea id="skill-description" {...register("description")} />
          </div>
          <label className="checkbox-row">
            <input type="checkbox" {...register("active")} /> Active for scheduling
          </label>
          <FormStatus status={status} />
          <button className="action-button" disabled={isSubmitting} type="submit">
            <Save aria-hidden="true" /> {isSubmitting ? "Saving…" : "Create skill"}
          </button>
        </form>
      ) : (
        <div className="message message-warning">Viewer access is read-only.</div>
      )}
    </aside>
  );
}
