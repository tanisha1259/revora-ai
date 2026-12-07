"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, createOrganization } from "@/lib/api";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2.5 text-sm text-ink shadow-sm transition placeholder:text-slate-400 focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

export function OnboardingForm({ email }: { email: string | null }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const organizationName = name.trim();

    if (organizationName.length < 2) {
      setError("Enter an organization name with at least 2 characters.");
      return;
    }
    if (organizationName.length > 120) {
      setError("Organization names can be up to 120 characters.");
      return;
    }

    setLoading(true);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();

    if (!session?.access_token) {
      router.replace("/login");
      return;
    }

    try {
      await createOrganization(session.access_token, organizationName);
      router.replace("/dashboard");
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error
          ? caught.message
          : "The organization could not be created. Try again.",
      );
      setLoading(false);
    }
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit} noValidate>
      {email ? (
        <div className="rounded-md border border-line bg-canvas px-3 py-2 text-xs text-muted">
          Signed in as <span className="font-medium text-ink">{email}</span>
        </div>
      ) : null}

      <div>
        <label className="text-sm font-medium text-ink" htmlFor="organization-name">
          Organization name
        </label>
        <input
          autoFocus
          className={inputClass}
          id="organization-name"
          maxLength={120}
          name="organizationName"
          onChange={(event) => setName(event.target.value)}
          placeholder="Harbor Hotel Group"
          required
          value={name}
        />
        <p className="mt-1 text-xs text-muted">
          This is the workspace your hotel teams will share.
        </p>
      </div>

      {error ? (
        <p
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          role="alert"
        >
          {error}
        </p>
      ) : null}

      <button
        className="inline-flex w-full items-center justify-center rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
        disabled={loading}
        type="submit"
      >
        {loading ? "Creating workspace…" : "Create organization"}
      </button>

      <p className="text-xs leading-5 text-muted">
        You will be added as the owner. Organization membership controls access to every hotel
        and revenue record in this workspace.
      </p>
    </form>
  );
}
