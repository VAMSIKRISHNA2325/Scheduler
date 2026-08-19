import { ShieldCheck } from "lucide-react";
import { redirect } from "next/navigation";

import { EmptyState } from "@/components/feedback/empty-state";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { apiRequest } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { getAppContext } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

type AuditEntry = components["schemas"]["AuditEntry"];
type ApiMeta = components["schemas"]["ApiMeta"];

export default async function AuditPage() {
  const context = await getAppContext();
  const membership = context.me.memberships.find((item) => item.factoryId === context.factoryId);
  if (membership?.role !== "ADMIN") redirect("/dashboard");
  const result = await loadPageData(
    () =>
      apiRequest<{ data: AuditEntry[]; meta: ApiMeta }>(
        `factories/${context.factoryId}/audit?limit=100`,
        { accessToken: context.accessToken, timeoutMs: 15_000 },
      ),
    { subject: "Audit log" },
  );
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const response = result.data;

  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Administration · append-only evidence</p>
          <h1>Audit log</h1>
          <p>
            The latest bounded factory actions, with actor, entity and request identifiers for
            investigation. Sensitive request bodies and credentials are never included.
          </p>
        </div>
        <span className="status-badge status-ok">
          <ShieldCheck aria-hidden="true" /> Admin only
        </span>
      </header>

      <section className="panel data-table-wrap" aria-label="Latest factory audit entries">
        {response.data.length ? (
          <table aria-label="Latest factory audit entries" className="data-table">
            <thead>
              <tr>
                <th scope="col">Recorded</th>
                <th scope="col">Action</th>
                <th scope="col">Entity</th>
                <th scope="col">Actor</th>
                <th scope="col">Request</th>
                <th scope="col">Summary</th>
              </tr>
            </thead>
            <tbody>
              {response.data.map((entry) => (
                <tr key={entry.id}>
                  <td>
                    {new Date(entry.createdAt).toLocaleString("en-IN", { timeZone: "UTC" })} UTC
                  </td>
                  <td className="code-value">{entry.action}</td>
                  <td>
                    {entry.entityType}
                    {entry.entityId ? (
                      <small className="code-value"> · {entry.entityId}</small>
                    ) : null}
                  </td>
                  <td className="code-value">{entry.userId ?? "system"}</td>
                  <td className="code-value">{entry.requestId ?? "not recorded"}</td>
                  <td className="code-value">{JSON.stringify(entry.summary)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState
            description="Actions appear here after an administrator changes factory data or configuration."
            title="No auditable factory actions have been recorded yet."
          />
        )}
      </section>
    </main>
  );
}
