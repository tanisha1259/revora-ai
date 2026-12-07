import Link from "next/link";
import { redirect } from "next/navigation";

import { DashboardShell } from "@/components/app/dashboard-shell";
import { LogoutButton } from "@/components/app/logout-button";
import { getMe, requireAuth } from "@/lib/auth";

export const instant = false;

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { user, accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  let me;
  try {
    me = await getMe(accessToken);
  } catch {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas px-5">
        <div className="w-full max-w-md rounded-lg border border-line bg-surface p-6 shadow-sm">
          <h1 className="text-lg font-semibold text-ink">We could not load your workspace</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            The API or database is unavailable. Check the backend configuration, then reload this
            page.
          </p>
          <div className="mt-5 flex items-center gap-3">
            <Link
              className="inline-flex rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover"
              href="/dashboard"
            >
              Reload
            </Link>
            <div className="w-32">
              <LogoutButton />
            </div>
          </div>
        </div>
      </div>
    );
  }

  const organization = me.organizations[0];
  if (!organization) {
    redirect("/onboarding");
  }

  return (
    <DashboardShell
      organization={{ name: organization.name, role: organization.role }}
      user={{
        email: me.user.email ?? user.email ?? null,
        fullName: me.profile.full_name ?? me.user.full_name,
      }}
    >
      {children}
    </DashboardShell>
  );
}
