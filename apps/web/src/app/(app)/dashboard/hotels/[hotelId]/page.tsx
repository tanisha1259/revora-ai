import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { AnalyticsIcon, ArrowIcon } from "@/components/icons";
import { BookingUpload } from "@/components/app/booking-upload";
import { HotelForm } from "@/components/app/hotel-form";
import {
  ApiError,
  getHotel,
  listBookingImports,
  listBookings,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import {
  formatDate,
  formatDateTime,
  formatMoneyExact,
  formatNumber,
} from "@/lib/format";

export const instant = false;

const PAGE_SIZE = 15;

const statusStyles: Record<string, string> = {
  confirmed: "border-sky-200 bg-sky-50 text-sky-700",
  checked_in: "border-primary/20 bg-primary-soft text-primary",
  checked_out: "border-line bg-canvas text-muted",
  cancelled: "border-red-200 bg-red-50 text-red-700",
  no_show: "border-amber-200 bg-warning-soft text-warning",
};

export default async function HotelDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ hotelId: string }>;
  searchParams: Promise<{ page?: string }>;
}) {
  const [{ hotelId }, query] = await Promise.all([params, searchParams]);
  const requestedPage = Number.parseInt(query.page ?? "1", 10);
  const page =
    Number.isFinite(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  let hotel;
  try {
    hotel = await getHotel(accessToken, hotelId);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      notFound();
    }
    throw error;
  }

  const [me, imports, bookings] = await Promise.all([
    getMe(accessToken),
    listBookingImports(accessToken, hotelId),
    listBookings(
      accessToken,
      hotelId,
      PAGE_SIZE + 1,
      (page - 1) * PAGE_SIZE,
    ),
  ]);
  const role = me.organizations.find(
    (organization) => organization.id === hotel.organization_id,
  )?.role;
  const canImport =
    role === "owner" || role === "admin" || role === "analyst";
  const hasSynthetic = imports.some((item) => item.data_label === "synthetic");
  const visibleBookings = bookings.slice(0, PAGE_SIZE);
  const hasNext = bookings.length > PAGE_SIZE;

  return (
    <div className="space-y-6">
      <div>
        <nav className="flex items-center gap-2 text-xs text-muted" aria-label="Breadcrumb">
          <Link className="hover:text-ink" href="/dashboard">
            Overview
          </Link>
          <span aria-hidden="true">/</span>
          <Link className="hover:text-ink" href="/dashboard/hotels">
            Hotels
          </Link>
          <span aria-hidden="true">/</span>
          <span className="text-ink">{hotel.name}</span>
        </nav>

        <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-semibold tracking-tight text-ink">{hotel.name}</h1>
              <span
                className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${
                  hotel.is_active
                    ? "border-primary/20 bg-primary-soft text-primary"
                    : "border-line bg-canvas text-muted"
                }`}
              >
                {hotel.is_active ? "Active" : "Inactive"}
              </span>
            </div>
            <p className="mt-1.5 text-sm text-muted">{hotel.location}</p>
            <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1.5 text-xs text-muted">
              <div className="flex gap-1.5">
                <dt>Timezone</dt>
                <dd className="font-medium text-ink">{hotel.timezone}</dd>
              </div>
              <div className="flex gap-1.5">
                <dt>Currency</dt>
                <dd className="font-medium text-ink">{hotel.currency}</dd>
              </div>
              <div className="flex gap-1.5">
                <dt>Rooms</dt>
                <dd className="tabular font-medium text-ink">
                  {formatNumber(hotel.room_capacity)}
                </dd>
              </div>
            </dl>
          </div>
          <Link
            className="inline-flex w-fit items-center gap-2 rounded-md border border-line bg-surface px-4 py-2.5 text-sm font-semibold text-ink transition hover:bg-canvas"
            href={`/dashboard/analytics?hotel=${hotel.id}`}
          >
            <AnalyticsIcon className="h-4 w-4" />
            Open analytics
            <ArrowIcon className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {hotel.can_manage ? (
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Hotel details</h2>
            <p className="mt-1 text-xs text-muted">
              Changes apply to future analytics calculations. Currency locks once bookings exist.
            </p>
          </div>
          <div className="px-5 py-5">
            <HotelForm hotel={hotel} />
          </div>
        </section>
      ) : (
        <section className="rounded-lg border border-line bg-surface px-5 py-4">
          <p className="text-xs text-muted">
            Your role can view this property and its bookings but cannot edit hotel settings.
          </p>
        </section>
      )}

      <BookingUpload
        canImport={canImport}
        canReplaceSynthetic={hotel.can_manage && hasSynthetic}
        currency={hotel.currency}
        hasSyntheticImport={hasSynthetic}
        hotelId={hotel.id}
      />

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-ink">Import history</h2>
            <p className="mt-1 text-xs text-muted">
              Provenance is retained for every committed file.
            </p>
          </div>
          <span className="text-xs text-muted">
            {formatNumber(imports.length)} import{imports.length === 1 ? "" : "s"}
          </span>
        </div>
        {imports.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-muted">
            No files imported yet. Upload a canonical CSV or load the synthetic sample.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-medium">File</th>
                  <th className="px-5 py-2.5 font-medium">Source</th>
                  <th className="px-5 py-2.5 text-right font-medium">Rows</th>
                  <th className="px-5 py-2.5 text-right font-medium">Imported</th>
                  <th className="px-5 py-2.5 text-right font-medium">Duplicates</th>
                  <th className="px-5 py-2.5 font-medium">Imported at</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {imports.map((item) => (
                  <tr key={item.id}>
                    <td className="max-w-[260px] truncate px-5 py-3 font-medium text-ink">
                      {item.filename}
                    </td>
                    <td className="px-5 py-3">
                      <span className="inline-flex items-center gap-1.5">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                            item.data_label === "synthetic"
                              ? "border-amber-200 bg-warning-soft text-warning"
                              : "border-line bg-canvas text-muted"
                          }`}
                        >
                          {item.data_label}
                        </span>
                        <span className="text-xs text-muted">
                          {item.source === "synthetic_sample" ? "sample" : "CSV upload"}
                        </span>
                      </span>
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(item.row_count)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatNumber(item.imported_count)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(item.duplicate_count)}
                    </td>
                    <td className="px-5 py-3 text-xs text-muted">
                      {formatDateTime(item.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-ink">Recent bookings</h2>
            <p className="mt-1 text-xs text-muted">
              Latest by arrival date, 15 per page. No guest identity is stored.
            </p>
          </div>
          <span className="text-xs text-muted">Page {formatNumber(page)}</span>
        </div>
        {visibleBookings.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-muted">
            {page > 1
              ? "No bookings on this page."
              : "No bookings imported for this hotel yet."}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] text-left text-sm">
              <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Booking</th>
                  <th className="px-5 py-2.5 font-medium">Arrival</th>
                  <th className="px-5 py-2.5 font-medium">Departure</th>
                  <th className="px-5 py-2.5 text-right font-medium">Nights</th>
                  <th className="px-5 py-2.5 text-right font-medium">Rooms</th>
                  <th className="px-5 py-2.5 text-right font-medium">ADR</th>
                  <th className="px-5 py-2.5 font-medium">Segment</th>
                  <th className="px-5 py-2.5 font-medium">Channel</th>
                  <th className="px-5 py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {visibleBookings.map((booking) => {
                  const nights = Math.round(
                    (Date.parse(booking.departure_date) -
                      Date.parse(booking.arrival_date)) /
                      86_400_000,
                  );
                  return (
                    <tr key={booking.external_booking_id}>
                      <td className="px-5 py-3 font-medium text-ink">
                        {booking.external_booking_id}
                      </td>
                      <td className="px-5 py-3 text-muted">{formatDate(booking.arrival_date)}</td>
                      <td className="px-5 py-3 text-muted">{formatDate(booking.departure_date)}</td>
                      <td className="tabular px-5 py-3 text-right text-muted">
                        {formatNumber(nights)}
                      </td>
                      <td className="tabular px-5 py-3 text-right text-muted">
                        {booking.room_quantity}
                      </td>
                      <td className="tabular px-5 py-3 text-right text-ink">
                        {formatMoneyExact(booking.adr, booking.currency)}
                      </td>
                      <td className="px-5 py-3 text-muted">{booking.market_segment}</td>
                      <td className="px-5 py-3 text-muted">{booking.channel}</td>
                      <td className="px-5 py-3">
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${
                            statusStyles[booking.status] ?? statusStyles.checked_out
                          }`}
                        >
                          {booking.status.replace(/_/g, " ")}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            Page {formatNumber(page)} · {PAGE_SIZE} rows per page
          </span>
          <div className="flex items-center gap-4">
            {page > 1 ? (
              <Link
                className="font-medium text-primary hover:underline"
                href={`/dashboard/hotels/${hotel.id}?page=${page - 1}`}
              >
                Previous
              </Link>
            ) : (
              <span className="text-line-strong">Previous</span>
            )}
            {hasNext ? (
              <Link
                className="font-medium text-primary hover:underline"
                href={`/dashboard/hotels/${hotel.id}?page=${page + 1}`}
              >
                Next
              </Link>
            ) : (
              <span className="text-line-strong">Next</span>
            )}
          </div>
        </div>
      </section>

      <p className="text-xs text-muted">
        Occupancy is calculated as room nights ÷ (active room capacity × reporting days).
        Realized revenue excludes future nights, cancellations, and no-shows.
      </p>
    </div>
  );
}
