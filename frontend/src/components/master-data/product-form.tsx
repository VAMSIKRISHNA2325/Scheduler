"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowDown, ArrowUp, Copy, Plus, Save, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { z } from "zod";

import { FormStatus } from "@/components/feedback/form-status";
import type { components } from "@/lib/api/generated/schema";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";
import type { ResourceItem } from "@/lib/app-context";

const operationSchema = z.object({
  ergonomicRiskScore: z.number().int().min(1).max(5),
  machineId: z.string().uuid("Choose a machine."),
  minimumLevel: z.number().int().min(1).max(5),
  name: z.string().min(1).max(160),
  operationCode: z
    .string()
    .min(1)
    .max(32)
    .regex(/^[A-Z0-9][A-Z0-9._/-]*$/),
  runMinutesPerUnit: z.number().int().positive(),
  setupMinutes: z.number().int().min(0),
  skillId: z.string().uuid("Choose a required skill."),
});
const schema = z.object({
  active: z.boolean(),
  code: z
    .string()
    .min(1)
    .max(32)
    .regex(/^[A-Z0-9][A-Z0-9._/-]*$/),
  familyCode: z.string().max(32).optional(),
  name: z.string().min(1).max(160),
  operations: z.array(operationSchema).min(1),
});
type Values = z.infer<typeof schema>;
type ProductDetail = components["schemas"]["ProductDetail"];
const blankOperation: Values["operations"][number] = {
  ergonomicRiskScore: 2,
  machineId: "",
  minimumLevel: 1,
  name: "",
  operationCode: "OP10",
  runMinutesPerUnit: 1,
  setupMinutes: 0,
  skillId: "",
};

export function ProductForm({
  factoryId,
  initialProduct,
  machines,
  skills,
}: {
  factoryId: string;
  initialProduct?: ProductDetail;
  machines: ResourceItem[];
  skills: ResourceItem[];
}) {
  const router = useRouter();
  const [status, setStatus] = useState<FormStatusValue | null>(null);
  const {
    control,
    formState: { errors, isSubmitting },
    getValues,
    handleSubmit,
    register,
    reset,
  } = useForm<Values>({
    defaultValues: {
      active: initialProduct?.active ?? true,
      code: initialProduct?.code ?? "",
      familyCode: initialProduct?.familyCode ?? "",
      name: initialProduct?.name ?? "",
      operations: initialProduct?.operations.map((operation) => ({
        ergonomicRiskScore: operation.ergonomicRiskScore,
        machineId: operation.machineOptions[0]?.machineId ?? "",
        minimumLevel: operation.skillRequirements[0]?.minimumLevel ?? 1,
        name: operation.name,
        operationCode: operation.operationCode,
        runMinutesPerUnit: operation.machineOptions[0]?.runMinutesPerUnit ?? 1,
        setupMinutes: operation.machineOptions[0]?.setupMinutes ?? 0,
        skillId: operation.skillRequirements[0]?.skillId ?? "",
      })) ?? [blankOperation],
    },
    resolver: zodResolver(schema),
  });
  const { append, fields, insert, move, remove } = useFieldArray({ control, name: "operations" });

  async function submit(values: Values) {
    setStatus(null);
    try {
      await apiRequestWithSession(
        initialProduct
          ? `factories/${factoryId}/products/${initialProduct.id}`
          : `factories/${factoryId}/products`,
        {
          body: {
            active: values.active,
            code: values.code,
            familyCode: values.familyCode || null,
            name: values.name,
            operations: values.operations.map((operation) => ({
              ergonomicRiskScore: operation.ergonomicRiskScore,
              machineOptions: [
                {
                  machineId: operation.machineId,
                  runMinutesPerUnit: operation.runMinutesPerUnit,
                  setupMinutes: operation.setupMinutes,
                },
              ],
              name: operation.name,
              operationCode: operation.operationCode,
              skillRequirements: [
                { minimumLevel: operation.minimumLevel, skillId: operation.skillId },
              ],
            })),
          },
          // Not the standard `If-Match` header: Vercel's edge treats that name as a real HTTP
          // conditional-request header and can answer a save with an empty 412 itself, never
          // forwarding it to the backend. This is an application-level version check instead.
          headers: initialProduct
            ? { "X-Expected-Version": String(initialProduct.routeVersion) }
            : undefined,
          method: initialProduct ? "PATCH" : "POST",
        },
      );
      if (!initialProduct) reset();
      setStatus({
        error: false,
        text: initialProduct
          ? `Routing version ${initialProduct.routeVersion + 1} saved.`
          : "Product routing version 1 created.",
      });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Product routing"));
    }
  }

  return (
    <aside className="panel form-panel product-routing-form" aria-labelledby="product-form-title">
      <h2 id="product-form-title">
        {initialProduct ? `Edit ${initialProduct.code} routing` : "Create product routing"}
      </h2>
      <p>Each ordered operation must have a machine option and required skill before release.</p>
      <form className="resource-form" onSubmit={handleSubmit(submit)} noValidate>
        <div className="form-grid">
          <div className="form-field">
            <label htmlFor="product-code">Product code</label>
            <input
              id="product-code"
              aria-invalid={Boolean(errors.code)}
              {...register("code", {
                onChange: (event) => (event.target.value = event.target.value.toUpperCase()),
              })}
            />
            {errors.code ? <p className="field-error">Use an uppercase product code.</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="family-code">Family</label>
            <input id="family-code" {...register("familyCode")} />
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="product-name">Name</label>
            <input aria-invalid={Boolean(errors.name)} id="product-name" {...register("name")} />
            {errors.name ? <p className="field-error">Enter a product name.</p> : null}
          </div>
        </div>
        <div className="routing-editor-toolbar">
          <div>
            <strong>Ordered routing</strong>
            <span aria-live="polite">
              {fields.length} {fields.length === 1 ? "operation" : "operations"}
            </span>
          </div>
          <button
            className="secondary-button"
            onClick={() =>
              append({ ...blankOperation, operationCode: `OP${(fields.length + 1) * 10}` })
            }
            type="button"
          >
            <Plus aria-hidden="true" /> Add operation
          </button>
        </div>
        <div className="form-section" aria-label="Ordered routing operations">
          {fields.map((field, index) => (
            <section className="operation-editor" key={field.id}>
              <h3>Operation {index + 1}</h3>
              <div className="button-row">
                <button
                  aria-label={`Move operation ${index + 1} up`}
                  className="secondary-button"
                  disabled={index === 0}
                  onClick={() => move(index, index - 1)}
                  type="button"
                >
                  <ArrowUp aria-hidden="true" />
                </button>
                <button
                  aria-label={`Move operation ${index + 1} down`}
                  className="secondary-button"
                  disabled={index === fields.length - 1}
                  onClick={() => move(index, index + 1)}
                  type="button"
                >
                  <ArrowDown aria-hidden="true" />
                </button>
                <button
                  className="secondary-button"
                  onClick={() => insert(index + 1, { ...getValues(`operations.${index}`) })}
                  type="button"
                >
                  <Copy aria-hidden="true" /> Duplicate
                </button>
                <button
                  className="danger-button"
                  disabled={fields.length === 1}
                  onClick={() => remove(index)}
                  type="button"
                >
                  <Trash2 aria-hidden="true" /> Remove
                </button>
              </div>
              <div className="form-grid operation-field-grid">
                <div className="form-field operation-field-code">
                  <label htmlFor={`operation-${index}-code`}>Code</label>
                  <input
                    id={`operation-${index}-code`}
                    {...register(`operations.${index}.operationCode`)}
                  />
                </div>
                <div className="form-field operation-field-risk">
                  <label htmlFor={`operation-${index}-risk`}>Risk score 1–5</label>
                  <input
                    id={`operation-${index}-risk`}
                    max="5"
                    min="1"
                    type="number"
                    {...register(`operations.${index}.ergonomicRiskScore`, {
                      valueAsNumber: true,
                    })}
                  />
                </div>
                <div className="form-field form-field-wide operation-field-name">
                  <label htmlFor={`operation-${index}-name`}>Name</label>
                  <input id={`operation-${index}-name`} {...register(`operations.${index}.name`)} />
                </div>
                <div className="form-field form-field-wide operation-field-machine">
                  <label htmlFor={`operation-${index}-machine`}>Machine option</label>
                  <select
                    id={`operation-${index}-machine`}
                    {...register(`operations.${index}.machineId`)}
                  >
                    <option value="">Choose a machine</option>
                    {machines
                      .filter((item) => item.active)
                      .map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.code} · {item.name}
                        </option>
                      ))}
                  </select>
                </div>
                <div className="form-field operation-field-setup">
                  <label htmlFor={`operation-${index}-setup`}>Setup minutes</label>
                  <input
                    id={`operation-${index}-setup`}
                    min="0"
                    type="number"
                    {...register(`operations.${index}.setupMinutes`, { valueAsNumber: true })}
                  />
                </div>
                <div className="form-field operation-field-run">
                  <label htmlFor={`operation-${index}-run`}>Run minutes / unit</label>
                  <input
                    id={`operation-${index}-run`}
                    min="1"
                    type="number"
                    {...register(`operations.${index}.runMinutesPerUnit`, { valueAsNumber: true })}
                  />
                </div>
                <div className="form-field operation-field-skill">
                  <label htmlFor={`operation-${index}-skill`}>Required skill</label>
                  <select
                    id={`operation-${index}-skill`}
                    {...register(`operations.${index}.skillId`)}
                  >
                    <option value="">Choose a skill</option>
                    {skills
                      .filter((item) => item.active)
                      .map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.code}
                        </option>
                      ))}
                  </select>
                </div>
                <div className="form-field operation-field-level">
                  <label htmlFor={`operation-${index}-level`}>Minimum level</label>
                  <input
                    id={`operation-${index}-level`}
                    max="5"
                    min="1"
                    type="number"
                    {...register(`operations.${index}.minimumLevel`, { valueAsNumber: true })}
                  />
                </div>
              </div>
            </section>
          ))}
        </div>
        <label className="checkbox-row">
          <input type="checkbox" {...register("active")} /> Active product
        </label>
        <FormStatus
          status={
            errors.operations
              ? {
                  error: true,
                  text: "Every operation needs valid machine, skill, time and risk fields.",
                }
              : null
          }
        />
        <FormStatus status={status} />
        <button
          className="action-button"
          disabled={isSubmitting || !machines.length || !skills.length}
          type="submit"
        >
          <Save aria-hidden="true" />{" "}
          {isSubmitting ? "Validating and saving…" : "Save routing version"}
        </button>
      </form>
    </aside>
  );
}
