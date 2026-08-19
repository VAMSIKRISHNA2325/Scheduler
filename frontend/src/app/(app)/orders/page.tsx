import { OrderForm } from "@/components/orders/order-form";
import { ResourceTable } from "@/components/master-data/resource-table";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";
import Link from "next/link";

export const dynamic = "force-dynamic";

export default async function OrdersPage() {
  const context = await getAppContext();
  const result = await loadPageData(
    () =>
      Promise.all([
        getFactoryResources(context, "orders"),
        getFactoryResources(context, "products"),
      ]),
    { subject: "Production orders" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [orders, products] = result.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  const canEdit = role === "ADMIN" || role === "PLANNER";
  const productNames = new Map(products.map((item) => [item.id, `${item.code} · ${item.name}`]));
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Demand · immutable release</p>
          <h1>Production orders</h1>
          <p>
            Draft work can change. Released work carries a frozen copy of its routing inputs for
            reproducible scheduling.
          </p>
        </div>
        <span className="data-chip">{orders.length} orders</span>
      </header>
      <div className="data-layout">
        <ResourceTable
          columns={[
            {
              label: "Order",
              value: (item) => (
                <Link className="table-link" href={`/orders/${item.id}`}>
                  {item.code}
                </Link>
              ),
            },
            {
              label: "Product",
              value: (item) => productNames.get(String(item.attributes.product_id)) ?? "Unknown",
            },
            {
              label: "Qty / priority",
              value: (item) =>
                `${String(item.attributes.quantity)} / P${String(item.attributes.priority)}`,
            },
            {
              label: "Due (UTC)",
              value: (item) =>
                new Date(String(item.attributes.due_at)).toLocaleString(undefined, {
                  timeZone: "UTC",
                }),
            },
            {
              label: "Status",
              value: (item) => <span className="data-chip">{String(item.attributes.status)}</span>,
            },
          ]}
          emptyMessage="Create a product routing, then add the first order."
          items={orders}
        />
        {canEdit ? (
          <OrderForm factoryId={context.factoryId} products={products} />
        ) : (
          <aside className="panel form-panel">Viewer access is read-only.</aside>
        )}
      </div>
    </main>
  );
}
