import Link from "next/link";

import { PageErrorState } from "@/components/feedback/page-error-state";
import { ProductForm } from "@/components/master-data/product-form";
import { apiRequest } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

interface Envelope<T> {
  data: T;
}

export default async function ProductDetailPage({
  params,
}: {
  params: Promise<{ productId: string }>;
}) {
  const { productId } = await params;
  const context = await getAppContext();
  const result = await loadPageData(
    () =>
      Promise.all([
        apiRequest<Envelope<components["schemas"]["ProductDetail"]>>(
          `factories/${context.factoryId}/products/${productId}`,
          { accessToken: context.accessToken },
        ),
        getFactoryResources(context, "machines"),
        getFactoryResources(context, "skills"),
      ]),
    { notFoundOn404: true, subject: "Product routing" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const [productResponse, machines, skills] = result.data;
  const product = productResponse.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Routing · optimistic version control</p>
          <h1>
            {product.code} · version {product.routeVersion}
          </h1>
          <p>
            Saving replaces the current draft routing atomically. Released orders keep their earlier
            immutable snapshot.
          </p>
        </div>
        <Link className="secondary-button" href="/master-data/products">
          Back to products
        </Link>
      </header>
      {role === "ADMIN" || role === "PLANNER" ? (
        <ProductForm
          factoryId={context.factoryId}
          initialProduct={product}
          machines={machines}
          skills={skills}
        />
      ) : (
        <section className="panel form-panel">Viewer access is read-only.</section>
      )}
    </main>
  );
}
