import Link from "next/link";
import { redirect } from "next/navigation";

import { IsolationIcon, ShieldIcon, ArrowIcon } from "@/components/icons";
import { getMe, requireAuth } from "@/lib/auth";

export const metadata = { title: "Settings" };
export const instant = false;

export default async function SettingsPage() {
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }
  const me = await getMe(accessToken);
  if (me.organizations.length === 0) {
    redirect("/onboarding");
  }
  const organization = me.organizations[0];

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">Workspace</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Settings</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Account, organization, and operational safeguards for this workspace.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Account</h2>
          </div>
          <dl className="space-y-3 px-5 py-4 text-sm">
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">Email</dt>
              <dd className="mt-0.5 text-ink">{me.user.email ?? "Not provided"}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">Name</dt>
              <dd className="mt-0.5 text-ink">{me.user.full_name ?? "Not provided"}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">
                Profile ID
              </dt>
              <dd className="mt-0.5 font-mono text-xs text-muted">{me.profile.id}</dd>
            </div>
          </dl>
          <p className="border-t border-line px-5 py-3 text-xs text-muted">
            Profile editing, password reset, MFA, invitations, and ownership transfer are not part
            of this milestone.
          </p>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Organization</h2>
          </div>
          <dl className="space-y-3 px-5 py-4 text-sm">
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">Name</dt>
              <dd className="mt-0.5 text-ink">{organization.name}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">Your role</dt>
              <dd className="mt-0.5 capitalize text-ink">{organization.role}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">
                Organization ID
              </dt>
              <dd className="mt-0.5 font-mono text-xs text-muted">{organization.id}</dd>
            </div>
          </dl>
          <p className="border-t border-line px-5 py-3 text-xs text-muted">
            Tenant isolation is enforced by PostgreSQL row-level security. Cross-tenant resources
            return 404 and never leak existence.
          </p>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <ShieldIcon className="h-4 w-4 text-primary" />
              Operational protection
            </h2>
          </div>
          <ul className="space-y-3 px-5 py-4 text-sm text-muted">
            <li>
              External booking ingestion is rate-limited per credential. Expensive AI, model
              training, and pricing generation calls are limited per user.
            </li>
            <li>
              Limits are operational safeguards, not subscription entitlements. They are configured
              with server environment variables and return a structured 429 with{" "}
              <code className="rounded bg-canvas px-1 py-0.5 text-[11px]">Retry-After</code>{" "}
              guidance.
            </li>
            <li>
              Counters are process-local by default. Multi-instance deployments must add a shared
              store such as Redis to enforce one global budget.
            </li>
          </ul>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <IsolationIcon className="h-4 w-4 text-primary" />
              Demo data
            </h2>
          </div>
          <div className="space-y-3 px-5 py-4 text-sm text-muted">
            <p>
              The public demo uses bundled synthetic fixtures only. It never calls the API,
              database, training jobs, or the language model, and it never reads private data.
            </p>
            <Link
              className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3 py-2 text-sm font-semibold text-ink hover:bg-canvas"
              href="/demo"
            >
              Open the public demo
              <ArrowIcon className="h-4 w-4" />
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}
