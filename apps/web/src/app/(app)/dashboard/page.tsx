import Link from "next/link";
import { redirect } from "next/navigation";

import { ArrowIcon, CheckIcon } from "@/components/icons";
import { getMe, requireAuth } from "@/lib/auth";

export const metadata = { title: "Overview" };
export const instant = false;

const readiness = [
  ["Organization", "Ready", true],
  ["Team membership", "Owner", true],
  ["Hotel portfolio", "Not configured", false],
  ["Booking data", "Not imported", false],
  ["Revenue analytics", "Awaiting data", false],
  ["Forecasting", "Planned", false],
] as const;

export default async function DashboardPage() {
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  const me = await getMe(accessToken);
  const organization = me.organizations[0];

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            {organization.name}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Overview</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            This workspace is ready for hotels and booking data. Revenue metrics stay empty until
            a validated import is connected.
          </p>
        </div>
        <Link
          className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover"
          href="/dashboard/hotels"
        >
          Set up hotels
          <ArrowIcon className="h-4 w-4" />
        </Link>
      </div>

      <section
        aria-label="Revenue summary"
        className="overflow-hidden rounded-lg border border-line bg-surface"
      >
        <div className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4">
          {["Occupancy", "ADR", "RevPAR", "Forecast demand"].map((label) => (
            <div className="bg-surface px-5 py-5" key={label}>
              <p className="text-xs font-medium text-muted">{label}</p>
              <p className="tabular mt-3 text-2xl font-semibold text-ink">—</p>
              <p className="mt-1 text-xs text-muted">Awaiting booking data</p>
            </div>
          ))}
        </div>
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>No synthetic or invented metrics are displayed in this workspace.</span>
          <span>Reporting currency and timezone are set during data import.</span>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Workspace readiness</h2>
            <p className="mt-1 text-xs text-muted">What is configured and what comes next.</p>
          </div>
          <ul className="divide-y divide-line">
            {readiness.map(([label, status, ready]) => (
              <li className="flex items-center justify-between gap-4 px-5 py-3" key={label}>
                <span className="text-sm text-ink">{label}</span>
                <span
                  className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                    ready ? "text-primary" : "text-muted"
                  }`}
                >
                  {ready ? <CheckIcon className="h-3.5 w-3.5" /> : null}
                  {status}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Recent activity</h2>
            <p className="mt-1 text-xs text-muted">Auditable events will appear here.</p>
          </div>
          <div className="px-5 py-10 text-center">
            <p className="text-sm font-medium text-ink">No activity yet</p>
            <p className="mx-auto mt-2 max-w-xs text-xs leading-5 text-muted">
              Imports, forecasts, pricing recommendations, and approvals will be recorded once
              those modules are enabled.
            </p>
          </div>
        </section>
      </div>

      <section className="rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Recommended next steps</h2>
        </div>
        <div className="grid gap-px bg-line sm:grid-cols-3">
          {[
            ["1", "Create your hotel", "Define the property, room count, and reporting context."],
            ["2", "Import bookings", "Validate a CSV before committing any revenue records."],
            ["3", "Review analytics", "Confirm occupancy, ADR, and RevPAR against your source data."],
          ].map(([step, title, body]) => (
            <div className="bg-surface px-5 py-5" key={step}>
              <span className="tabular text-xs font-semibold text-primary">0{step}</span>
              <p className="mt-2 text-sm font-semibold text-ink">{title}</p>
              <p className="mt-1 text-xs leading-5 text-muted">{body}</p>
            </div>
          ))}
        </div>
        <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
          Hotel management and CSV ingestion are planned for M2 and M3. This milestone focuses on
          secure authentication and organization onboarding.
        </div>
      </section>
    </div>
  );
}
