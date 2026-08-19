import { ProductForm } from "@/components/master-data/product-form";
import { ActiveState, ResourceTable } from "@/components/master-data/resource-table";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";
import Link from "next/link";

export const dynamic = "force-dynamic";

export default async function ProductsPage() {
  const context = await getAppContext();
  const result = await loadPageData(
    () =>
      Promise.all([
        getFactoryResources(context, "products"),
        getFactoryResources(context, "machines"),
        getFactoryResources(context, "skills"),
      ]),
    { subject: "Products and routings" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [products, machines, skills] = result.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  const canEdit = role === "ADMIN" || role === "PLANNER";
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Master data · process definition</p>
          <h1>Products & routings</h1>
          <p>
            Build ordered, versioned operations with explicit alternatives and human qualifications.
          </p>
        </div>
        <span className="data-chip">{products.length} products</span>
      </header>
      <div className="data-layout products-data-layout">
        {canEdit ? (
          <ProductForm factoryId={context.factoryId} machines={machines} skills={skills} />
        ) : (
          <aside className="panel form-panel">Viewer access is read-only.</aside>
        )}
        <ResourceTable
          columns={[
            {
              label: "Code",
              value: (item) => (
                <Link className="table-link" href={`/master-data/products/${item.id}`}>
                  {item.code}
                </Link>
              ),
            },
            { label: "Product", value: (item) => item.name },
            { label: "Family", value: (item) => String(item.attributes.family_code ?? "—") },
            {
              label: "Route version",
              value: (item) => (
                <span className="data-chip">v{String(item.attributes.route_version ?? 1)}</span>
              ),
            },
            { label: "State", value: (item) => <ActiveState active={item.active} /> },
          ]}
          emptyMessage="Add machines and skills, then define a complete routing."
          items={products}
        />
      </div>
    </main>
  );
}
