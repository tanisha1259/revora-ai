import Link from "next/link";
import { redirect } from "next/navigation";

import { AnalyticsFilters } from "@/components/app/analytics-filters";
import { OccupancyChart, RevenueBar, RevenueChart } from "@/components/app/charts";
import { DataProvenance } from "@/components/app/data-provenance";
import { ArrowIcon, CalendarIcon, HotelIcon } from "@/components/icons";
import { ApiError, fetchAnalytics, fetchFreshness, listHotels, type AnalyticsResponse, type DataFreshness } from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  formatMoneyExact,
  formatNumber,
  formatPercent,
} from "@/lib/format";

export const metadata = { title: "Analytics" };
export const instant = false;

function isoDate(date: Date) {
  return date.toISOString().slice(0, 10);
}

function defaultRange() {
  const end = new Date();
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - 29);
  return { start: isoDate(start), end: isoDate(end) };
}

type SearchParams = {
  hotel?: string;
  start?: string;
  end?: string;
};

export default async function AnalyticsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const query = await searchParams;
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  const me = await getMe(accessToken);
  const organization = me.organizations[0];
  if (!organization) {
    redirect("/onboarding");
  }

  const hotels = await listHotels(accessToken, organization.id, false);
  if (hotels.length === 0) {
    return (
      <div className="space-y-6">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Revenue intelligence
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Analytics</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Occupancy, ADR, RevPAR, revenue, and booking behaviour for one property at a time.
          </p>
        </div>
        <section className="rounded-lg border border-line bg-surface px-5 py-14 text-center">
          <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
            <HotelIcon className="h-5 w-5" />
          </span>
          <p className="mt-4 text-sm font-semibold text-ink">No active hotel to analyse</p>
          <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-muted">
            Create an active property first. Analytics stay empty until bookings are imported;
            no placeholder metrics are shown.
          </p>
          <Link
            className="mt-4 inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover"
            href="/dashboard/hotels"
          >
            Manage hotels
            <ArrowIcon className="h-4 w-4" />
          </Link>
        </section>
      </div>
    );
  }

  const selectedHotel =
    hotels.find((hotel) => hotel.id === query.hotel) ?? hotels[0];
  const defaults = defaultRange();
  const start = query.start ?? defaults.start;
  const end = query.end ?? defaults.end;

  let analytics: AnalyticsResponse | null = null;
  let freshness: DataFreshness | null = null;
  let loadError: string | null = null;
  try {
    analytics = await fetchAnalytics(accessToken, selectedHotel.id, start, end);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/login");
    }
    loadError =
      error instanceof Error
        ? error.message
        : "Analytics could not be loaded for this property.";
  }
  try {
    freshness = await fetchFreshness(accessToken, selectedHotel.id);
  } catch {
    freshness = null;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Revenue intelligence
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Analytics</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {analytics
              ? `${analytics.hotel.name} · ${formatDate(analytics.start_date)} to ${formatDate(
                  analytics.end_date,
                )} · ${formatNumber(analytics.days)} days`
              : `${selectedHotel.name} · ${formatDate(start)} to ${formatDate(end)}`}
          </p>
        </div>
        <Link
          className="inline-flex w-fit items-center gap-2 rounded-md border border-line bg-surface px-4 py-2.5 text-sm font-semibold text-ink transition hover:bg-canvas"
          href={`/dashboard/hotels/${selectedHotel.id}`}
        >
          <HotelIcon className="h-4 w-4" />
          Hotel & imports
        </Link>
      </div>

      <AnalyticsFilters
        end={end}
        hotelId={selectedHotel.id}
        hotels={hotels.map((hotel) => ({
          id: hotel.id,
          name: hotel.name,
          currency: hotel.currency,
        }))}
        start={start}
      />

      {analytics ? <DataProvenance labels={analytics.data_labels} /> : null}

      {freshness &&
      (freshness.bookings_newer_than_forecast ||
        freshness.bookings_newer_than_cancellation ||
        freshness.bookings_newer_than_pricing) ? (
        <div className="rounded-md border border-amber-200 bg-warning-soft px-4 py-3 text-sm text-warning">
          Booking data changed after a stored model run. Latest booking change{" "}
          {formatDateTime(freshness.latest_booking_change_at)} · forecast{" "}
          {formatDateTime(freshness.forecast_trained_at)} · cancellation{" "}
          {formatDateTime(freshness.cancellation_trained_at)} · pricing{" "}
          {formatDateTime(freshness.pricing_generated_at)}. Regenerate from each page; stored runs
          keep their original timestamps and are never presented as live.
        </div>
      ) : null}

      {loadError ? (
        <section className="rounded-lg border border-red-200 bg-red-50 px-5 py-4">
          <h2 className="text-sm font-semibold text-red-800">Analytics unavailable</h2>
          <p className="mt-1 text-sm text-red-700">{loadError}</p>
          <p className="mt-2 text-xs text-red-700">
            Check the selected dates, currency consistency, and that the API is reachable.
          </p>
        </section>
      ) : analytics ? (
        <AnalyticsContent analytics={analytics} />
      ) : null}
    </div>
  );
}

function AnalyticsContent({ analytics }: { analytics: AnalyticsResponse }) {
  const { kpis, daily, monthly } = analytics;
  const hasStayData = kpis.booked.room_nights > 0;
  const maxSegmentRevenue = Math.max(
    0,
    ...analytics.market_segments.map((row) => row.room_revenue),
  );
  const maxChannelRevenue = Math.max(
    0,
    ...analytics.channels.map((row) => row.room_revenue),
  );

  const primary = [
    {
      label: "Realized occupancy",
      value: formatPercent(kpis.realized.occupancy),
      hint: `${formatNumber(kpis.realized.room_nights)} of ${formatNumber(
        kpis.realized.available_room_nights,
      )} room nights`,
    },
    {
      label: "Realized ADR",
      value: formatMoneyExact(kpis.realized.adr, analytics.currency),
      hint: "Average daily rate, room revenue only",
    },
    {
      label: "Realized RevPAR",
      value: formatMoneyExact(kpis.realized.revpar, analytics.currency),
      hint: "Revenue per available room",
    },
    {
      label: "Realized room revenue",
      value: formatCurrency(kpis.realized.room_revenue, analytics.currency),
      hint: "Consumed stay nights only",
    },
  ];

  return (
    <>
      {!hasStayData ? (
        <section className="rounded-lg border border-line bg-surface px-5 py-4">
          <p className="text-sm font-medium text-ink">No stay nights in this range</p>
          <p className="mt-1 text-xs leading-5 text-muted">
            Import canonical booking data for this hotel, or widen the date range. Metrics stay at
            zero rather than showing estimates.
          </p>
          <Link
            className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
            href={`/dashboard/hotels/${analytics.hotel.id}`}
          >
            Import bookings
            <ArrowIcon className="h-3.5 w-3.5" />
          </Link>
        </section>
      ) : null}

      <section
        aria-label="Realized revenue metrics"
        className="overflow-hidden rounded-lg border border-line bg-surface"
      >
        <div className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4">
          {primary.map((metric) => (
            <div className="bg-surface px-5 py-5" key={metric.label}>
              <p className="text-xs font-medium text-muted">{metric.label}</p>
              <p className="tabular mt-2 text-2xl font-semibold text-ink">
                {metric.value}
              </p>
              <p className="mt-1 text-xs text-muted">{metric.hint}</p>
            </div>
          ))}
        </div>
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            Reporting currency {analytics.currency} · capacity{" "}
            {formatNumber(analytics.hotel.room_capacity)} rooms
          </span>
          <span>Realized excludes future nights, cancellations, and no-shows.</span>
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Booked and projected</h2>
          <p className="mt-1 text-xs text-muted">
            Includes confirmed future stays. Realized and booked revenue are never combined.
          </p>
        </div>
        <div className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4">
          {[
            ["Booked occupancy", formatPercent(kpis.booked.occupancy)],
            [
              "Booked revenue",
              formatCurrency(kpis.booked.room_revenue, analytics.currency),
            ],
            ["Booked ADR", formatMoneyExact(kpis.booked.adr, analytics.currency)],
            ["Booked RevPAR", formatMoneyExact(kpis.booked.revpar, analytics.currency)],
          ].map(([label, value]) => (
            <div className="bg-surface px-5 py-4" key={label}>
              <p className="text-xs text-muted">{label}</p>
              <p className="tabular mt-1.5 text-lg font-semibold text-ink">{value}</p>
            </div>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-px border-t border-line bg-line sm:grid-cols-3 lg:grid-cols-5">
          {[
            ["Bookings", formatNumber(kpis.booking_volume)],
            ["Cancellation rate", formatPercent(kpis.cancellation_rate)],
            ["No-show rate", formatPercent(kpis.no_show_rate)],
            [
              "Average lead time",
              `${formatNumber(kpis.average_lead_time_days, 1)} days`,
            ],
            [
              "Average stay",
              `${formatNumber(kpis.average_length_of_stay_nights, 1)} nights`,
            ],
          ].map(([label, value]) => (
            <div className="bg-surface px-5 py-3" key={label}>
              <p className="text-xs text-muted">{label}</p>
              <p className="tabular mt-1 text-sm font-semibold text-ink">{value}</p>
            </div>
          ))}
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Daily occupancy</h2>
            <p className="mt-1 text-xs text-muted">
              Room nights ÷ available rooms for each stay date.
            </p>
          </div>
          <div className="px-5 py-5">
            <OccupancyChart data={daily} />
          </div>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Monthly room revenue</h2>
            <p className="mt-1 text-xs text-muted">
              Stay revenue grouped by month for the selected range.
            </p>
          </div>
          <div className="px-5 py-5">
            <RevenueChart currency={analytics.currency} data={monthly} />
          </div>
        </section>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <BreakdownTable
          currency={analytics.currency}
          firstColumn="Segment"
          max={maxSegmentRevenue}
          rows={analytics.market_segments}
          title="Market segments"
        />
        <BreakdownTable
          currency={analytics.currency}
          firstColumn="Channel"
          max={maxChannelRevenue}
          rows={analytics.channels}
          title="Booking channels"
        />
      </div>

      <section className="rounded-lg border border-line bg-surface">
        <div className="flex items-center gap-2 border-b border-line px-5 py-4">
          <CalendarIcon className="h-4 w-4 text-muted" />
          <h2 className="text-sm font-semibold text-ink">Method and assumptions</h2>
        </div>
        <ul className="grid gap-2 px-5 py-4 text-xs leading-5 text-muted sm:grid-cols-2">
          {analytics.assumptions.map((assumption) => (
            <li className="flex gap-2" key={assumption}>
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-line-strong" />
              {assumption}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function BreakdownTable({
  title,
  firstColumn,
  rows,
  currency,
  max,
}: {
  title: string;
  firstColumn: string;
  rows: AnalyticsResponse["market_segments"];
  currency: string;
  max: number;
}) {
  return (
    <section className="overflow-hidden rounded-lg border border-line bg-surface">
      <div className="border-b border-line px-5 py-4">
        <h2 className="text-sm font-semibold text-ink">{title}</h2>
        <p className="mt-1 text-xs text-muted">
          Active stays only, clipped to the selected range.
        </p>
      </div>
      {rows.length === 0 ? (
        <div className="px-5 py-8 text-center text-xs text-muted">
          No bookings in this range.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[440px] text-left text-sm">
            <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-5 py-2.5 font-medium">{firstColumn}</th>
                <th className="px-5 py-2.5 text-right font-medium">Bookings</th>
                <th className="px-5 py-2.5 text-right font-medium">Room nights</th>
                <th className="px-5 py-2.5 text-right font-medium">ADR</th>
                <th className="px-5 py-2.5 text-right font-medium">Revenue</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row) => (
                <tr key={row.key}>
                  <td className="px-5 py-3 font-medium text-ink">{row.key}</td>
                  <td className="tabular px-5 py-3 text-right text-muted">
                    {formatNumber(row.booking_count)}
                  </td>
                  <td className="tabular px-5 py-3 text-right text-muted">
                    {formatNumber(row.room_nights, 1)}
                  </td>
                  <td className="tabular px-5 py-3 text-right text-muted">
                    {formatMoneyExact(row.adr, currency)}
                  </td>
                  <td className="tabular px-5 py-3 text-right text-ink">
                    <span className="inline-flex flex-col items-end gap-1">
                      <span>{formatCurrency(row.room_revenue, currency)}</span>
                      <RevenueBar max={max} value={row.room_revenue} />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
