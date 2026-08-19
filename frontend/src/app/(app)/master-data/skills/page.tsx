import { ActiveState, ResourceTable } from "@/components/master-data/resource-table";
import { SkillForm } from "@/components/master-data/skill-form";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext, getFactoryResources } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export const dynamic = "force-dynamic";

export default async function SkillsPage() {
  const context = await getAppContext();
  const result = await loadPageData(() => getFactoryResources(context, "skills"), {
    subject: "Skills",
  });
  if (!result.ok)
    return (
      <main className="planner-page" id="main-content">
        <PageErrorState failure={result.failure} variant="page" />
      </main>
    );
  const items = result.data;
  const role = context.me.memberships.find((item) => item.factoryId === context.factoryId)?.role;
  return (
    <main className="planner-page" id="main-content">
      <header className="planner-page-heading">
        <div>
          <p className="page-kicker">Master data · qualification</p>
          <h1>Skills</h1>
          <p>Define the capabilities used to qualify workers for routing operations.</p>
        </div>
        <span className="data-chip">{items.length} skills</span>
      </header>
      <div className="data-layout">
        <ResourceTable
          columns={[
            { label: "Code", value: (item) => <span className="code-value">{item.code}</span> },
            { label: "Name", value: (item) => item.name },
            { label: "Description", value: (item) => String(item.attributes.description ?? "—") },
            { label: "State", value: (item) => <ActiveState active={item.active} /> },
          ]}
          emptyMessage="Create the first capability before assigning worker qualifications."
          items={items}
        />
        <SkillForm canEdit={role === "ADMIN" || role === "PLANNER"} factoryId={context.factoryId} />
      </div>
    </main>
  );
}
