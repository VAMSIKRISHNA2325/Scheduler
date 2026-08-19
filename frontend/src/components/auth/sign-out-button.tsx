"use client";

import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { createClient } from "@/lib/supabase/browser";

export function SignOutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function signOut(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    try {
      const { error } = await createClient().auth.signOut({ scope: "local" });
      if (error) {
        form.submit();
        return;
      }
      router.replace("/login");
      router.refresh();
    } catch {
      form.submit();
    }
  }

  return (
    <form action="/auth/sign-out" method="post" onSubmit={signOut}>
      <button
        aria-label={busy ? "Signing out" : "Sign out"}
        className="topbar-icon"
        disabled={busy}
        type="submit"
      >
        <LogOut aria-hidden="true" />
      </button>
    </form>
  );
}
