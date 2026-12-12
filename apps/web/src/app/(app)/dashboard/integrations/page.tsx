import Link from "next/link";
import { redirect } from "next/navigation";

import { IntegrationsWorkspace } from "@/components/app/integrations-workspace";
import { ArrowIcon, HotelIcon, ShieldIcon } from "@/components/icons";
import {
  ApiError,
  fetchIntegrationStatus,
  listHotels,
  listIntegrationCredentials,
  type IntegrationCredentialSummary,
  type IntegrationStatus,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";

export const metadata = { title: "Integrations" };
export const instant = false;

type SearchParams = { hotel?: string };

export default async function IntegrationsPage({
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
            Property connections
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Integrations</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Connect a PMS with hotel-scoped API keys and monitor inbound booking events.
          </p>
        </div>
        <section className="rounded-lg border border-line bg-surface px-5 py-14 text-center">
          <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
            <HotelIcon className="h-5 w-5" />
          </span>
          <p className="mt-4 text-sm font-semibold text-ink">No active hotel to connect</p>
          <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-muted">
            Create a property first, then issue a key that can only ingest bookings for that hotel.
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
  let credentials: IntegrationCredentialSummary[] = [];
  let status: IntegrationStatus | null = null;
  let loadError: string | null = null;

  if (selectedHotel.can_manage) {
    try {
      [credentials, status] = await Promise.all([
        listIntegrationCredentials(accessToken, selectedHotel.id),
        fetchIntegrationStatus(accessToken, selectedHotel.id),
      ]);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        redirect("/login");
      }
      loadError =
        error instanceof Error ? error.message : "Integration data could not be loaded.";
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Property connections
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Integrations</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {selectedHotel.name} · hotel-scoped keys · idempotent, ordered booking events
          </p>
        </div>
        <form className="flex flex-wrap items-end gap-2" action="/dashboard/integrations" method="get">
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

      <div className="grid gap-3 text-xs text-muted sm:grid-cols-3">
        <div className="rounded-md border border-line bg-surface px-4 py-3">
          <p className="font-semibold uppercase tracking-wide">Last successful sync</p>
          <p className="mt-1 text-sm text-ink">
            {formatDateTime(status?.last_successful_sync_at)}
          </p>
        </div>
        <div className="rounded-md border border-line bg-surface px-4 py-3">
          <p className="font-semibold uppercase tracking-wide">Latest event</p>
          <p className="mt-1 text-sm text-ink">{formatDateTime(status?.latest_event_at)}</p>
        </div>
        <div className="rounded-md border border-line bg-surface px-4 py-3">
          <p className="font-semibold uppercase tracking-wide">Credential scope</p>
          <p className="mt-1 text-sm text-ink">Booking ingestion only</p>
        </div>
      </div>

      {loadError ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {loadError}
        </div>
      ) : null}

      {!selectedHotel.can_manage ? (
        <div className="rounded-md border border-line bg-surface px-4 py-3 text-sm text-muted">
          <ShieldIcon className="mr-2 inline h-4 w-4 text-primary" />
          You can view integration status, but only owners and admins can create or revoke keys.
        </div>
      ) : null}

      <IntegrationsWorkspace
        canManage={selectedHotel.can_manage}
        hotelId={selectedHotel.id}
        initialCredentials={credentials}
        initialStatus={status}
      />
    </div>
  );
}
