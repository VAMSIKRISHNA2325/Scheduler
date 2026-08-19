import Link from "next/link";

import { EmptyState } from "@/components/feedback/empty-state";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { apiRequest } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { getAppContext } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

interface Envelope<T> {
  data: T;
}

interface SnapshotOperation {
  ergonomicRiskScore?: number;
  machineOptions?: unknown[];
  name?: string;
  operationCode?: string;
  sequenceNo?: number;
  skillRequirements?: unknown[];
}

function snapshotOperations(snapshot: Record<string, unknown>): SnapshotOperation[] {
  const operations = snapshot.operations;
  if (!Array.isArray(operations)) return [];
  return operations.filter(
    (item): item is SnapshotOperation => typeof item === "object" && item !== null,
  );
}

export default async function OrderDetailPage({
  params,
}: {
  params: Promise<{ orderId: string }>;
}) {
  const context = await getAppContext();
  const { orderId } = await params;
  const result = await loadPageData(
    () =>
      apiRequest<Envelope<components["schemas"]["OrderDetail"]>>(
        `factories/${context.factoryId}/orders/${orderId}`,
        { accessToken: context.accessToken },
      ),
    { notFoundOn404: true, subject: "Order detail" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const order = result.data.data;
  const operations = snapshotOperations(order.routingSnapshot);
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Order · frozen scheduling input</p>
          <h1>{order.code}</h1>
          <p>
            {order.status === "DRAFT"
              ? "This order is still a draft; release validates the live routing and freezes a copy."
              : `Released against routing version ${order.routingVersionSnapshot}. This snapshot is immutable.`}
          </p>
        </div>
        <Link className="secondary-button" href="/orders">
          Back to orders
        </Link>
      </header>
      <section className="kpi-grid" aria-label="Order summary">
        <article className="kpi-card">
          <span>Status</span>
          <strong>{order.status}</strong>
        </article>
        <article className="kpi-card">
          <span>Quantity</span>
          <strong>{order.quantity}</strong>
        </article>
        <article className="kpi-card">
          <span>Priority</span>
          <strong>P{order.priority}</strong>
        </article>
        <article className="kpi-card">
          <span>Due (UTC)</span>
          <strong>{new Date(order.dueAt).toISOString().slice(0, 16)}</strong>
        </article>
      </section>
      <section className="panel data-table-wrap" aria-labelledby="snapshot-title">
        <div className="panel-heading">
          <div>
            <p className="page-kicker">Immutable record</p>
            <h2 id="snapshot-title">Routing snapshot</h2>
          </div>
          <span className="data-chip">{operations.length} operations</span>
        </div>
        {operations.length ? (
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Sequence</th>
                <th scope="col">Operation</th>
                <th scope="col">Risk index</th>
                <th scope="col">Machine options</th>
                <th scope="col">Skill requirements</th>
              </tr>
            </thead>
            <tbody>
              {operations.map((operation, index) => (
                <tr key={`${operation.operationCode ?? "operation"}-${index}`}>
                  <td>{operation.sequenceNo ?? index + 1}</td>
                  <td>
                    <span className="code-value">{operation.operationCode ?? "—"}</span>
                    <br />
                    {operation.name ?? "Unnamed operation"}
                  </td>
                  <td>{operation.ergonomicRiskScore ?? "—"}</td>
                  <td>{operation.machineOptions?.length ?? 0}</td>
                  <td>{operation.skillRequirements?.length ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState
            description="A draft order receives this snapshot only after successful release validation."
            title="No frozen operations."
          />
        )}
      </section>
    </main>
  );
}
