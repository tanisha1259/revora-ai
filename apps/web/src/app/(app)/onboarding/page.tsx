import { redirect } from "next/navigation";

import { OnboardingForm } from "@/components/app/onboarding-form";
import { AuthShell } from "@/components/auth/auth-shell";
import { getMe, requireAuth } from "@/lib/auth";

export const metadata = { title: "Create organization" };
export const instant = false;

export default async function OnboardingPage() {
  const { user, accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  let organizationCount = 0;
  let serviceUnavailable = false;

  try {
    const me = await getMe(accessToken);
    organizationCount = me.organizations.length;
  } catch {
    serviceUnavailable = true;
  }

  if (organizationCount > 0) {
    redirect("/dashboard");
  }

  return (
    <AuthShell
      title="Create your organization"
      subtitle="Set up the tenant that will hold your hotels, teams, and revenue data."
      footer={
        <span>
          Signed in as <span className="font-medium text-ink">{user.email}</span>
        </span>
      }
    >
      {serviceUnavailable ? (
        <div className="text-sm leading-6 text-muted" role="alert">
          <p className="font-medium text-ink">The workspace service is unavailable.</p>
          <p className="mt-2">
            Check that the FastAPI service is running and the database is configured, then reload
            this page.
          </p>
        </div>
      ) : (
        <OnboardingForm email={user.email ?? null} />
      )}
    </AuthShell>
  );
}
