import { createBrowserClient } from "@supabase/ssr";

import { requireSupabasePublicConfig } from "@/lib/config/public";

export function createClient() {
  const { supabasePublishableKey, supabaseUrl } = requireSupabasePublicConfig();
  return createBrowserClient(supabaseUrl, supabasePublishableKey);
}
