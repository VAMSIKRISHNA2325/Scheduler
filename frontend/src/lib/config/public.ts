export interface PublicConfig {
  apiBaseUrl: string;
  appName: string;
  defaultTimezone: string;
  supabasePublishableKey?: string;
  supabaseUrl?: string;
}

export function getPublicConfig(): PublicConfig {
  return {
    apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
    appName: process.env.NEXT_PUBLIC_APP_NAME ?? "Human-Centric Scheduler",
    defaultTimezone: process.env.NEXT_PUBLIC_DEFAULT_TIMEZONE ?? "Asia/Kolkata",
    supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL,
    supabasePublishableKey: process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
  };
}

export function requireSupabasePublicConfig(): Required<
  Pick<PublicConfig, "supabasePublishableKey" | "supabaseUrl">
> {
  const { supabasePublishableKey, supabaseUrl } = getPublicConfig();
  if (!supabaseUrl || !supabasePublishableKey) {
    throw new Error("Supabase public authentication configuration is unavailable.");
  }
  return { supabasePublishableKey, supabaseUrl };
}
