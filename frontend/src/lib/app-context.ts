import { redirect } from "next/navigation";
import { cache } from "react";

import { apiRequest } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { createClient } from "@/lib/supabase/server";

export type AuthMe = components["schemas"]["AuthMeData"];
export type FactoryDashboard = components["schemas"]["FactoryDashboard"];
type ApiResourceItem = components["schemas"]["ResourceListItem"];
export type ResourceItem = Omit<ApiResourceItem, "attributes"> & {
  attributes: Record<string, unknown>;
};

interface Envelope<T> {
  data: T;
  meta: components["schemas"]["ApiMeta"];
}

export interface AppContext {
  accessToken: string;
  factory: AuthMe["memberships"][number];
  factoryId: string;
  me: AuthMe;
}

export async function loadAppContext(): Promise<AppContext> {
  const supabase = await createClient();
  const claims = await supabase.auth.getClaims();
  if (!claims.data?.claims) redirect("/login");
  const session = await supabase.auth.getSession();
  const accessToken = session.data.session?.access_token;
  if (!accessToken) redirect("/login");
  // Serverless cold starts on the backend (large OR-Tools/pandas bundle) have been observed
  // taking 7-9s; 8s was too tight and caused real production dashboard failures on a cold
  // function. 15s gives comfortable headroom while still bounding worst-case load time.
  const me = await apiRequest<Envelope<AuthMe>>("auth/me", { accessToken, timeoutMs: 15_000 });
  const factory = me.data.memberships[0];
  if (!factory) redirect("/access-pending");
  return {
    accessToken,
    factory,
    factoryId: factory.factoryId,
    me: me.data,
  };
}

export const getAppContext = cache(loadAppContext);

export async function getFactoryDashboard(context: AppContext): Promise<FactoryDashboard> {
  const response = await apiRequest<Envelope<FactoryDashboard>>(`factories/${context.factoryId}`, {
    accessToken: context.accessToken,
    timeoutMs: 15_000,
  });
  return response.data;
}

export async function getFactoryResources(
  context: AppContext,
  resource: "calendars" | "machines" | "orders" | "products" | "skills" | "workers",
): Promise<ResourceItem[]> {
  const response = await apiRequest<Envelope<ApiResourceItem[]>>(
    `factories/${context.factoryId}/${resource}`,
    { accessToken: context.accessToken, timeoutMs: 15_000 },
  );
  return response.data.map((item) => ({ ...item, attributes: item.attributes ?? {} }));
}
