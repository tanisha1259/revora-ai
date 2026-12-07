"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { createBrowserSupabaseClient } from "@/lib/supabase/client";

export function LogoutButton({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const [loading, setLoading] = useState(false);

  async function handleLogout() {
    setLoading(true);
    const supabase = createBrowserSupabaseClient();
    await supabase.auth.signOut();
    router.replace("/login");
    router.refresh();
  }

  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-md border border-line text-sm font-medium text-muted transition hover:border-line-strong hover:bg-canvas hover:text-ink disabled:opacity-60 ${
        compact ? "px-2.5 py-2" : "w-full px-3 py-2"
      }`}
      disabled={loading}
      onClick={handleLogout}
      type="button"
    >
      <svg
        aria-hidden="true"
        className="h-4 w-4"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={1.6}
        viewBox="0 0 24 24"
      >
        <path d="M9 4H5v16h4" />
        <path d="M13 8l4 4-4 4" />
        <path d="M17 12H9" />
      </svg>
      {loading ? "Signing out…" : "Sign out"}
    </button>
  );
}
