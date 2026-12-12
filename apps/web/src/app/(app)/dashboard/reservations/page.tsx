import Link from "next/link";
import { redirect } from "next/navigation";

import { ReservationsWorkspace } from "@/components/app/reservations-workspace";
import { ArrowIcon, CalendarIcon } from "@/components/icons";
import {
  ApiError,
  fetchFreshness,
  listHotels,
  listReservations,
  type DataFreshness,
  type ReservationListResponse,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import { formatDate, formatDateTime } from "@/lib/format";

export const metadata = { title: "Reservations" };
export const instant = false;

export const RESERVATION_STATUSES = [
  "confirmed",
  "checked_in",
  "checked_out",
  "cancelled",
  "no_show",
] as const;

type SearchParams = {
  hotel?: string;
  search?: string;
  status?: string;
  arrival_from?: string;
  arrival_to?: string;
  page?: string;
};

export default async function ReservationsPage({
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
            Reservation control
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Reservations</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Manage bookings, follow status transitions, and keep an auditable history.
          </p>
        </div>
        <section className="rounded-lg border border-line bg-surface px-5 py-14 text-center">
          <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
            <CalendarIcon className="h-5 w-5" />
          </span>
          <p className="mt-4 text-sm font-semibold text-ink">No active hotel to manage</p>
          <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-muted">
            Create a property first. Reservations stay empty until bookings are imported, synced,
            or created manually.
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

  const selectedHotel = hotels.find((hotel) => hotel.id === query.hotel) ?? hotels[0];
  const page = Math.max(1, Number.parseInt(query.page ?? "1", 10) || 1);

  let reservations: ReservationListResponse | null = null;
  let freshness: DataFreshness | null = null;
  let loadError: string | null = null;
  try {
    reservations = await listReservations(accessToken, selectedHotel.id, {
      search: query.search,
      status: query.status,
      arrivalFrom: query.arrival_from,
      arrivalTo: query.arrival_to,
      page,
      pageSize: 25,
    });
    freshness = await fetchFreshness(accessToken, selectedHotel.id);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/login");
    }
    loadError =
      error instanceof Error ? error.message : "Reservations could not be loaded.";
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Reservation control
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Reservations</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {selectedHotel.name} · {formatDate(new Date().toISOString().slice(0, 10))}
            {reservations ? ` · ${reservations.total} reservations` : ""}
          </p>
        </div>
        <form
          className="flex flex-wrap items-end gap-2"
          action="/dashboard/reservations"
          method="get"
        >
          <label className="text-xs font-medium text-muted">
            Hotel
            <select
              className="mt-1 block rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink"
              defaultValue={selectedHotel.id}
              name="hotel"
            >
              {hotels.map((hotel) => (
                <option key={hotel.id} value={hotel.id}>
                  {hotel.name}
                </option>
              ))}
            </select>
          </label>
          <button
            className="rounded-md border border-line bg-surface px-3 py-2 text-sm font-semibold text-ink hover:bg-canvas"
            type="submit"
          >
            Apply
          </button>
        </form>
      </div>

      {loadError ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {loadError}
        </div>
      ) : null}

      {freshness && freshness.bookings_newer_than_forecast ? (
        <div className="rounded-md border border-amber-200 bg-warning-soft px-4 py-3 text-sm text-warning">
          Booking data changed after the latest demand forecast (
          {formatDateTime(freshness.forecast_trained_at)}). Regenerate forecasts from the
          Forecasting page when you want updated projections. Stored forecasts are never relabelled
          as live.
        </div>
      ) : null}

      <div className="grid gap-3 text-xs text-muted sm:grid-cols-3">
        <div className="rounded-md border border-line bg-surface px-4 py-3">
          <p className="font-semibold uppercase tracking-wide">Latest booking change</p>
          <p className="mt-1 text-sm text-ink">
            {formatDateTime(reservations?.latest_booking_change_at ?? null)}
          </p>
        </div>
        <div className="rounded-md border border-line bg-surface px-4 py-3">
          <p className="font-semibold uppercase tracking-wide">Last successful sync</p>
          <p className="mt-1 text-sm text-ink">
            {formatDateTime(reservations?.last_synchronization_at ?? null)}
          </p>
        </div>
        <div className="rounded-md border border-line bg-surface px-4 py-3">
          <p className="font-semibold uppercase tracking-wide">Latest model run</p>
          <p className="mt-1 text-sm text-ink">
            {formatDateTime(freshness?.forecast_trained_at ?? null)}
          </p>
        </div>
      </div>

      <div className="rounded-lg border border-line bg-surface px-5 py-4">
        <form
          action="/dashboard/reservations"
          className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5"
          method="get"
        >
          <input name="hotel" type="hidden" value={selectedHotel.id} />
          <label className="text-xs font-medium text-muted">
            Search
            <input
              className="mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink"
              defaultValue={query.search ?? ""}
              name="search"
              placeholder="Booking ID, room, segment, channel"
            />
          </label>
          <label className="text-xs font-medium text-muted">
            Status
            <select
              className="mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink"
              defaultValue={query.status ?? ""}
              name="status"
            >
              <option value="">All statuses</option>
              {RESERVATION_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status.replace(/_/g, " ")}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs font-medium text-muted">
            Arrival from
            <input
              className="mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink"
              defaultValue={query.arrival_from ?? ""}
              name="arrival_from"
              type="date"
            />
          </label>
          <label className="text-xs font-medium text-muted">
            Arrival to
            <input
              className="mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink"
              defaultValue={query.arrival_to ?? ""}
              name="arrival_to"
              type="date"
            />
          </label>
          <div className="flex items-end">
            <button
              className="w-full rounded-md bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
              type="submit"
            >
              Filter reservations
            </button>
          </div>
        </form>
      </div>

      <ReservationsWorkspace
        canManage={selectedHotel.can_manage}
        currency={selectedHotel.currency}
        hotelId={selectedHotel.id}
        initial={reservations}
        queryString={(() => {
          const params = new URLSearchParams();
          params.set("hotel", selectedHotel.id);
          if (query.search) params.set("search", query.search);
          if (query.status) params.set("status", query.status);
          if (query.arrival_from) params.set("arrival_from", query.arrival_from);
          if (query.arrival_to) params.set("arrival_to", query.arrival_to);
          return params.toString();
        })()}
      />
    </div>
  );
}
