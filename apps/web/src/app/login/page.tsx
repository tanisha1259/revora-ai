import Link from "next/link";

import { AuthShell } from "@/components/auth/auth-shell";
import { LoginForm } from "@/components/auth/login-form";
import { safeNextPath } from "@/lib/redirects";

export const metadata = { title: "Sign in" };
export const instant = false;

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string; error?: string }>;
}) {
  const params = await searchParams;
  const nextPath = safeNextPath(params.next);
  const callbackFailed = Boolean(params.error);

  return (
    <AuthShell
      title="Sign in to Revora"
      subtitle="Access your organization's revenue workspace."
      footer={
        <>
          New to Revora?{" "}
          <Link className="font-medium text-primary hover:underline" href="/signup">
            Create an account
          </Link>
        </>
      }
    >
      <>
        {callbackFailed ? (
          <p
            className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800"
            role="alert"
          >
            The confirmation link could not be verified. Sign in, or request a new confirmation
            email.
          </p>
        ) : null}
        <LoginForm nextPath={nextPath} />
      </>
    </AuthShell>
  );
}
