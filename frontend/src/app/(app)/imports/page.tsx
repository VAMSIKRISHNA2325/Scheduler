import { ImportCentre } from "@/components/imports/import-centre";
import { getAppContext } from "@/lib/app-context";

export const dynamic = "force-dynamic";

export default async function ImportsPage() {
  const context = await getAppContext();
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Controlled ingestion</p>
          <h1>Import centre</h1>
          <p>
            Preview normalized rows and factory references before one all-or-nothing database
            commit.
          </p>
        </div>
        <span className="data-chip">UTF-8 · 5,000 row limit</span>
      </header>
      {role === "VIEWER" ? (
        <section className="message message-warning">Viewer access is read-only.</section>
      ) : (
        <ImportCentre factoryId={context.factoryId} />
      )}
    </main>
  );
}
