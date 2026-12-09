import Link from "next/link";
import { redirect } from "next/navigation";

import { DataProvenance } from "@/components/app/data-provenance";
import { ArrowIcon, CheckIcon } from "@/components/icons";
import {
  ApiError,
  fetchAnalytics,
  fetchPricing,
  listBookingImports,
  listHotels,
  type AnalyticsResponse,
  type BookingImportHistoryItem,
  type PricingResponse,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import {
  formatCurrency,
  formatMoneyExact,
  formatNumber,
  formatPercent,
} from "@/lib/format";

export const metadata = { title: "Overview" };
export const instant = false;

export default async function DashboardPage() {
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  const me = await getMe(accessToken);
  const organization = me.organizations[0];
  const hotels = await listHotels(accessToken, organization.id);
  const activeHotels = hotels.filter((hotel) => hotel.is_active);
  const focusHotel = activeHotels[0] ?? hotels[0];

  let analytics: AnalyticsResponse | null = null;
  let imports: BookingImportHistoryItem[] = [];
  let pricing: PricingResponse | null = null;
  if (focusHotel) {
    const end = new Date();
    const start = new Date(end);
    start.setUTCDate(start.getUTCDate() - 29);
    const [analyticsResult, importsResult, pricingResult] = await Promise.allSettled([
      fetchAnalytics(
        accessToken,
        focusHotel.id,
        start.toISOString().slice(0, 10),
        end.toISOString().slice(0, 10),
      ),
      listBookingImports(accessToken, focusHotel.id),
      fetchPricing(accessToken, focusHotel.id, 30),
    ]);
    if (analyticsResult.status === "fulfilled") {
      analytics = analyticsResult.value;
    } else if (!(analyticsResult.reason instanceof ApiError)) {
      throw analyticsResult.reason;
    }
    if (importsResult.status === "fulfilled") {
      imports = importsResult.value;
    } else if (!(importsResult.reason instanceof ApiError)) {
      throw importsResult.reason;
    }
    if (pricingResult.status === "fulfilled") {
      pricing = pricingResult.value;
    } else if (!(pricingResult.reason instanceof ApiError)) {
      throw pricingResult.reason;
    }
  }

  const importCount = imports.length;
  const datasetLabels = Array.from(
    new Set(imports.map((item) => item.data_label)),
  );
  const hasBookings = importCount > 0;
  const hasStayNights = Boolean(analytics && analytics.kpis.booked.room_nights > 0);

  const kpis = analytics
    ? [
        {
          label: "Occupancy",
          value: formatPercent(analytics.kpis.realized.occupancy),
          hint: "Realized, last 30 days",
        },
        {
          label: "ADR",
          value: formatMoneyExact(analytics.kpis.realized.adr, analytics.currency),
          hint: "Room revenue only",
        },
        {
          label: "RevPAR",
          value: formatMoneyExact(analytics.kpis.realized.revpar, analytics.currency),
          hint: "Per available room",
        },
        {
          label: "Room revenue",
          value: formatCurrency(
            analytics.kpis.realized.room_revenue,
            analytics.currency,
          ),
          hint: "Realized stays",
        },
      ]
    : null;

  const readiness = [
    ["Organization", "Ready", true],
    ["Team membership", organization.role.replace(/^\w/, (c) => c.toUpperCase()), true],
    [
      "Hotel portfolio",
      hotels.length === 0
        ? "Not configured"
        : `${hotels.length} propert${hotels.length === 1 ? "y" : "ies"}`,
      hotels.length > 0,
    ],
    [
      "Booking data",
      hasBookings
        ? datasetLabels.length > 1
          ? "Mixed dataset"
          : datasetLabels.includes("synthetic")
            ? "Synthetic sample"
            : "Imported"
        : "Not imported",
      hasBookings,
    ],
    ["Revenue analytics", hasStayNights ? "Available" : "Awaiting data", hasStayNights],
    [
      "Demand forecast",
      hasStayNights ? "Ready to train" : "Awaiting history",
      hasStayNights,
    ],
    [
      "Cancellation risk",
      hasStayNights ? "Ready to train" : "Awaiting outcomes",
      hasStayNights,
    ],
    [
      "Pricing recommendations",
      pricing?.run
        ? `Run v${pricing.run.version} ready`
        : hasStayNights
          ? "Train a forecast first"
          : "Awaiting history",
      Boolean(pricing?.run),
    ],
  ] as const;

  const setupSteps = [
    {
      step: "01",
      title: "Create your hotel",
      done: hotels.length > 0,
      body:
        hotels.length > 0
          ? `${hotels.length} propert${hotels.length === 1 ? "y" : "ies"} configured.`
          : "Define the property, room count, and reporting context.",
    },
    {
      step: "02",
      title: "Import bookings",
      done: hasBookings,
      body: hasBookings
        ? `${formatNumber(importCount)} import${importCount === 1 ? "" : "s"} recorded with provenance.`
        : "Validate a CSV before committing any revenue records.",
    },
    {
      step: "03",
      title: "Review analytics",
      done: hasStayNights,
      body: hasStayNights
        ? "Realized and booked metrics are available."
        : "Occupancy, ADR, and RevPAR appear once stay nights exist.",
    },
  ];

  const nextStep = !hotels.length
    ? "Next: create your first hotel to unlock imports and analytics."
    : !hasBookings
      ? "Next: import a validated CSV or the labelled synthetic sample."
      : !hasStayNights
        ? "Next: widen the date range or import stay nights that have already occurred."
        : pricing?.run
          ? "Next: review the pricing simulation, compare strategies, and treat every recommendation as advisory."
          : "Next: train the demand and cancellation models, then generate a constrained pricing plan.";

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            {organization.name}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Overview</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {focusHotel
              ? `Realized performance for ${focusHotel.name} over the last 30 days. Booked and projected revenue is separated in Analytics.`
              : "Add a property, import validated booking data, and revenue metrics will appear here. No placeholder numbers are shown."}
          </p>
        </div>
        <Link
          className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover"
          href={hotels.length ? "/dashboard/analytics" : "/dashboard/hotels"}
        >
          {hotels.length ? "Open analytics" : "Set up hotels"}
          <ArrowIcon className="h-4 w-4" />
        </Link>
      </div>

      <DataProvenance labels={datasetLabels} />

      <section
        aria-label="Revenue summary"
        className="overflow-hidden rounded-lg border border-line bg-surface"
      >
        <div className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4">
          {(kpis ?? ["Occupancy", "ADR", "RevPAR", "Room revenue"].map((label) => ({
            label,
            value: "—",
            hint: "Awaiting booking data",
          }))).map((metric) => (
            <div className="bg-surface px-5 py-5" key={metric.label}>
              <p className="text-xs font-medium text-muted">{metric.label}</p>
              <p className="tabular mt-3 text-2xl font-semibold text-ink">{metric.value}</p>
              <p className="mt-1 text-xs text-muted">{metric.hint}</p>
            </div>
          ))}
        </div>
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            {focusHotel
              ? `${focusHotel.name} · ${focusHotel.currency} · ${focusHotel.room_capacity} rooms`
              : "No synthetic or invented metrics are displayed in this workspace."}
          </span>
          <Link className="text-primary hover:underline" href="/dashboard/analytics">
            Realized versus booked metrics
          </Link>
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
            <p className="mt-1 text-xs text-muted">Import provenance appears on each hotel.</p>
          </div>
          <div className="px-5 py-10 text-center">
            <p className="text-sm font-medium text-ink">
              {hotels.length ? "Review import history" : "No activity yet"}
            </p>
            <p className="mx-auto mt-2 max-w-xs text-xs leading-5 text-muted">
              {hotels.length
                ? "Open a hotel to see uploaded files, synthetic sample imports, duplicates skipped, and data labels."
                : "Create a hotel, then import a validated booking CSV. Every file is recorded with its source and data label."}
            </p>
            <Link
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
              href="/dashboard/hotels"
            >
              {hotels.length ? "View hotels" : "Create a hotel"}
              <ArrowIcon className="h-3.5 w-3.5" />
            </Link>
          </div>
        </section>
      </div>

      <section className="rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Setup and next steps</h2>
        </div>
        <div className="grid gap-px bg-line sm:grid-cols-3">
          {setupSteps.map(({ step, title, body, done }) => (
            <div className="bg-surface px-5 py-5" key={step}>
              <span
                className={`tabular inline-flex items-center gap-1.5 text-xs font-semibold ${
                  done ? "text-primary" : "text-muted"
                }`}
              >
                {done ? <CheckIcon className="h-3.5 w-3.5" /> : null}
                {done ? "Complete" : step}
              </span>
              <p className="mt-2 text-sm font-semibold text-ink">{title}</p>
              <p className="mt-1 text-xs leading-5 text-muted">{body}</p>
            </div>
          ))}
        </div>
        <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
          {nextStep}
        </div>
      </section>
    </div>
  );
}
