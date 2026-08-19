"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { PackagePlus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormStatus } from "@/components/feedback/form-status";
import { toFormStatus, type FormStatusValue } from "@/lib/api/failure";
import { apiRequestWithSession } from "@/lib/api/session-client";
import type { ResourceItem } from "@/lib/app-context";

const schema = z
  .object({
    code: z
      .string()
      .min(1)
      .max(40)
      .regex(/^[A-Z0-9][A-Z0-9._/-]*$/),
    dueAt: z.string().min(1),
    latePenaltyRupees: z.number().min(0),
    materialReadyAt: z.string().min(1),
    notes: z.string().max(2000).optional(),
    priority: z.number().int().min(1).max(5),
    productId: z.string().uuid(),
    quantity: z.number().int().positive(),
    releaseAt: z.string().min(1),
    releaseImmediately: z.boolean(),
  })
  .refine((value) => new Date(value.materialReadyAt) >= new Date(value.releaseAt), {
    message: "Material-ready time cannot precede release.",
    path: ["materialReadyAt"],
  })
  .refine((value) => new Date(value.dueAt) > new Date(value.releaseAt), {
    message: "Due time must be after release.",
    path: ["dueAt"],
  });
type Values = z.infer<typeof schema>;

function localDefault(hours: number): string {
  const value = new Date(Date.now() + hours * 60 * 60 * 1000);
  value.setMinutes(value.getMinutes() - value.getTimezoneOffset());
  return value.toISOString().slice(0, 16);
}

export function OrderForm({
  factoryId,
  products,
}: {
  factoryId: string;
  products: ResourceItem[];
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
      code: "",
      dueAt: localDefault(48),
      latePenaltyRupees: 0,
      materialReadyAt: localDefault(0),
      notes: "",
      priority: 3,
      productId: products[0]?.id ?? "",
      quantity: 1,
      releaseAt: localDefault(0),
      releaseImmediately: true,
    },
    resolver: zodResolver(schema),
  });

  async function submit(values: Values) {
    setStatus(null);
    try {
      const response = await apiRequestWithSession<{ data: { id: string } }>(
        `factories/${factoryId}/orders`,
        {
          body: {
            code: values.code,
            dueAt: new Date(values.dueAt).toISOString(),
            latePenaltyPaisePerMinute: Math.round(values.latePenaltyRupees * 100),
            materialReadyAt: new Date(values.materialReadyAt).toISOString(),
            notes: values.notes || null,
            priority: values.priority,
            productId: values.productId,
            quantity: values.quantity,
            releaseAt: new Date(values.releaseAt).toISOString(),
          },
          method: "POST",
        },
      );
      if (values.releaseImmediately) {
        await apiRequestWithSession(`factories/${factoryId}/orders/${response.data.id}/release`, {
          method: "POST",
        });
      }
      reset();
      setStatus({
        error: false,
        text: values.releaseImmediately
          ? "Order released with an immutable routing snapshot."
          : "Draft order created.",
      });
      router.refresh();
    } catch (error) {
      setStatus(toFormStatus(error, "Production order"));
    }
  }

  return (
    <aside className="panel form-panel" aria-labelledby="order-form-title">
      <h2 id="order-form-title">Create production order</h2>
      <p>Times are entered locally and normalized to UTC by the browser before submission.</p>
      <form className="resource-form" onSubmit={handleSubmit(submit)} noValidate>
        <div className="form-grid">
          <div className="form-field form-field-wide">
            <label htmlFor="order-code">Order code</label>
            <input
              id="order-code"
              aria-invalid={Boolean(errors.code)}
              {...register("code", {
                onChange: (event) => (event.target.value = event.target.value.toUpperCase()),
              })}
            />
            {errors.code ? <p className="field-error">Use an uppercase order code.</p> : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="order-product">Product / current route</label>
            <select
              aria-invalid={Boolean(errors.productId)}
              id="order-product"
              {...register("productId")}
            >
              <option value="">Choose a product</option>
              {products
                .filter((item) => item.active)
                .map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.code} · {item.name} · v{String(item.attributes.route_version ?? 1)}
                  </option>
                ))}
            </select>
            {errors.productId ? <p className="field-error">Choose a product.</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="order-quantity">Quantity</label>
            <input
              id="order-quantity"
              min="1"
              type="number"
              {...register("quantity", { valueAsNumber: true })}
            />
            {errors.quantity ? <p className="field-error">Enter a positive quantity.</p> : null}
          </div>
          <div className="form-field">
            <label htmlFor="order-priority">Priority</label>
            <select id="order-priority" {...register("priority", { valueAsNumber: true })}>
              {[1, 2, 3, 4, 5].map((priority) => (
                <option key={priority} value={priority}>
                  {priority} {priority === 5 ? "· urgent" : ""}
                </option>
              ))}
            </select>
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="order-release">Release</label>
            <input id="order-release" type="datetime-local" {...register("releaseAt")} />
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="order-material">Material ready</label>
            <input
              id="order-material"
              aria-invalid={Boolean(errors.materialReadyAt)}
              type="datetime-local"
              {...register("materialReadyAt")}
            />
            {errors.materialReadyAt ? (
              <p className="field-error">{errors.materialReadyAt.message}</p>
            ) : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="order-due">Due</label>
            <input
              id="order-due"
              aria-invalid={Boolean(errors.dueAt)}
              type="datetime-local"
              {...register("dueAt")}
            />
            {errors.dueAt ? <p className="field-error">{errors.dueAt.message}</p> : null}
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="order-penalty">Late penalty INR / minute</label>
            <input
              id="order-penalty"
              min="0"
              step="0.01"
              type="number"
              {...register("latePenaltyRupees", { valueAsNumber: true })}
            />
          </div>
          <div className="form-field form-field-wide">
            <label htmlFor="order-notes">Notes</label>
            <textarea id="order-notes" {...register("notes")} />
          </div>
        </div>
        <label className="checkbox-row">
          <input type="checkbox" {...register("releaseImmediately")} /> Validate routing and release
          immediately
        </label>
        <FormStatus status={status} />
        <button className="action-button" disabled={isSubmitting || !products.length} type="submit">
          <PackagePlus aria-hidden="true" /> {isSubmitting ? "Creating…" : "Create order"}
        </button>
      </form>
    </aside>
  );
}
