"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { createBrowserSupabaseClient } from "@/lib/supabase/client";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2.5 text-sm text-ink shadow-sm transition placeholder:text-slate-400 focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

export function SignupForm() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [confirmationSent, setConfirmationSent] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    if (!fullName.trim() || !email.trim()) {
      setError("Enter your name and work email.");
      return;
    }
    if (password.length < 8) {
      setError("Use at least 8 characters for your password.");
      return;
    }
    if (password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }

    setLoading(true);
    const supabase = createBrowserSupabaseClient();
    const { data, error: signUpError } = await supabase.auth.signUp({
      email: email.trim(),
      password,
      options: {
        data: { full_name: fullName.trim() },
        emailRedirectTo: `${window.location.origin}/auth/callback?next=/onboarding`,
      },
    });

    if (signUpError) {
      setError(signUpError.message);
      setLoading(false);
      return;
    }

    if (data.session) {
      router.replace("/onboarding");
      router.refresh();
      return;
    }

    setConfirmationSent(true);
    setLoading(false);
  }

  if (confirmationSent) {
    return (
      <div className="text-sm leading-6 text-muted">
        <p className="font-medium text-ink">Check your email to confirm your account.</p>
        <p className="mt-2">
          We sent a confirmation link to <span className="font-medium text-ink">{email}</span>.
          Open it to finish creating your workspace.
        </p>
        <Link className="mt-5 inline-block font-medium text-primary hover:underline" href="/login">
          Return to sign in
        </Link>
      </div>
    );
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit} noValidate>
      <div>
        <label className="text-sm font-medium text-ink" htmlFor="full-name">
          Full name
        </label>
        <input
          autoComplete="name"
          className={inputClass}
          id="full-name"
          name="fullName"
          onChange={(event) => setFullName(event.target.value)}
          placeholder="Alex Morgan"
          required
          value={fullName}
        />
      </div>

      <div>
        <label className="text-sm font-medium text-ink" htmlFor="email">
          Work email
        </label>
        <input
          autoComplete="email"
          className={inputClass}
          id="email"
          name="email"
          onChange={(event) => setEmail(event.target.value)}
          placeholder="you@hotel.com"
          required
          type="email"
          value={email}
        />
      </div>

      <div>
        <label className="text-sm font-medium text-ink" htmlFor="password">
          Password
        </label>
        <input
          autoComplete="new-password"
          className={inputClass}
          id="password"
          minLength={8}
          name="password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <p className="mt-1 text-xs text-muted">At least 8 characters.</p>
      </div>

      <div>
        <label className="text-sm font-medium text-ink" htmlFor="confirm-password">
          Confirm password
        </label>
        <input
          autoComplete="new-password"
          className={inputClass}
          id="confirm-password"
          name="confirmPassword"
          onChange={(event) => setConfirmPassword(event.target.value)}
          required
          type="password"
          value={confirmPassword}
        />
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
        {loading ? "Creating account…" : "Create account"}
      </button>
    </form>
  );
}
