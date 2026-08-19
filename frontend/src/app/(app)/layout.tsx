import { AppShell } from "@/components/shell/app-shell";
import { PageErrorState } from "@/components/feedback/page-error-state";
import { getAppContext } from "@/lib/app-context";
import { loadPageData } from "@/lib/page-data";

export default async function AppLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const result = await loadPageData(getAppContext, { subject: "Planning workspace" });
  if (!result.ok)
    return (
      <main id="main-content">
        <PageErrorState failure={result.failure} variant="page">
          <form action="/auth/sign-out" method="post">
            <button className="secondary-button" type="submit">
              Sign out
            </button>
          </form>
        </PageErrorState>
      </main>
    );
  return <AppShell context={result.data}>{children}</AppShell>;
}
