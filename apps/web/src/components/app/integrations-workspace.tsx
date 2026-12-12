"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import {
  ApiError,
  createIntegrationCredential,
  fetchIntegrationStatus,
  revokeIntegrationCredential,
  type IntegrationCredentialCreated,
  type IntegrationCredentialSummary,
  type IntegrationStatus,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

const eventStyles: Record<string, string> = {
  processed: "border-primary/20 bg-primary-soft text-primary",
  duplicate: "border-sky-200 bg-sky-50 text-sky-700",
  stale: "border-amber-200 bg-warning-soft text-warning",
  rejected: "border-red-200 bg-red-50 text-red-700",
};

export function IntegrationsWorkspace({
  hotelId,
  canManage,
  initialCredentials,
  initialStatus,
}: {
  hotelId: string;
  canManage: boolean;
  initialCredentials: IntegrationCredentialSummary[];
  initialStatus: IntegrationStatus | null;
}) {
  const router = useRouter();
  const [credentials, setCredentials] = useState(initialCredentials);
  const [status, setStatus] = useState(initialStatus);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<IntegrationCredentialCreated | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function token(): Promise<string | null> {
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return null;
    }
    return session.access_token;
  }

  function fail(caught: unknown) {
    if (caught instanceof ApiError && caught.status === 401) {
      router.replace("/login");
      return;
    }
    setError(caught instanceof Error ? caught.message : "The request could not be completed.");
  }

  async function handleCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setBusy("create");
    const accessToken = await token();
    if (!accessToken) return;
    try {
      const result = await createIntegrationCredential(accessToken, hotelId, name.trim());
      setCreated(result);
      setCredentials((current) => [result, ...current]);
      setName("");
      setNotice("Credential created. Copy the key now; it will not be shown again.");
      router.refresh();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function handleRevoke(credential: IntegrationCredentialSummary) {
    if (!window.confirm(`Revoke ${credential.name}? PMS requests using this key will fail immediately.`)) {
      return;
    }
    setError(null);
    setNotice(null);
    setBusy(`revoke:${credential.id}`);
    const accessToken = await token();
    if (!accessToken) return;
    try {
      const updated = await revokeIntegrationCredential(accessToken, hotelId, credential.id);
      setCredentials((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setNotice(`${updated.name} revoked.`);
      router.refresh();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function refreshEvents() {
    setError(null);
    setBusy("refresh");
    const accessToken = await token();
    if (!accessToken) return;
    try {
      setStatus(await fetchIntegrationStatus(accessToken, hotelId));
      router.refresh();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-md border border-primary/20 bg-primary-soft px-4 py-3 text-sm text-primary">
          {notice}
        </div>
      ) : null}

      {created ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-5 py-4">
          <p className="text-sm font-semibold text-amber-900">
            Copy this API key now. It is shown once and stored only as a hash.
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <code className="break-all rounded-md border border-amber-200 bg-white px-3 py-2 text-xs text-ink">
              {created.key}
            </code>
            <button
              className="rounded-md border border-amber-300 bg-white px-3 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100"
              onClick={() => {
                void navigator.clipboard.writeText(created.key);
              }}
              type="button"
            >
              Copy key
            </button>
            <button
              className="text-xs font-semibold text-amber-900 underline"
              onClick={() => setCreated(null)}
              type="button"
            >
              I have stored it
            </button>
          </div>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Hotel credentials</h2>
            <p className="mt-1 text-xs text-muted">
              Keys are scoped to this hotel and can only ingest booking events. They cannot read
              analytics, AI output, account data, or other hotels.
            </p>
          </div>

          {canManage ? (
            <form className="flex flex-wrap items-end gap-3 border-b border-line px-5 py-4" onSubmit={handleCreate}>
              <label className="min-w-[200px] flex-1 text-xs font-medium text-muted">
                Credential name
                <input
                  className={inputClass}
                  maxLength={80}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="PMS production"
                  value={name}
                />
              </label>
              <button
                className="rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-60"
                disabled={busy === "create" || name.trim().length === 0}
                type="submit"
              >
                {busy === "create" ? "Creating…" : "Create key"}
              </button>
            </form>
          ) : (
            <p className="border-b border-line px-5 py-4 text-xs text-muted">
              Only organization owners and admins can create or revoke integration keys.
            </p>
          )}

          <ul className="divide-y divide-line">
            {credentials.length === 0 ? (
              <li className="px-5 py-8 text-center text-xs text-muted">
                No credentials yet. Create one to connect a PMS.
              </li>
            ) : (
              credentials.map((credential) => (
                <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-3" key={credential.id}>
                  <div>
                    <p className="text-sm font-semibold text-ink">
                      {credential.name}
                      {credential.revoked_at ? (
                        <span className="ml-2 rounded border border-red-200 bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-red-700">
                          revoked
                        </span>
                      ) : null}
                    </p>
                    <p className="mt-0.5 font-mono text-xs text-muted">
                      {credential.key_prefix}••••••••
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted">
                      Created {formatDateTime(credential.created_at)} · last used{" "}
                      {formatDateTime(credential.last_used_at)}
                    </p>
                  </div>
                  {canManage && !credential.revoked_at ? (
                    <button
                      className="rounded-md border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50 disabled:opacity-60"
                      disabled={busy === `revoke:${credential.id}`}
                      onClick={() => handleRevoke(credential)}
                      type="button"
                    >
                      Revoke
                    </button>
                  ) : null}
                </li>
              ))
            )}
          </ul>
        </section>

        <section className="rounded-lg border border-line bg-surface px-5 py-4 text-sm">
          <h2 className="text-sm font-semibold text-ink">Integration API</h2>
          <p className="mt-1 text-xs leading-5 text-muted">
            Send versioned booking events to{" "}
            <code className="rounded bg-canvas px-1 py-0.5 text-[11px]">
              POST /integrations/bookings/events
            </code>{" "}
            with the header{" "}
            <code className="rounded bg-canvas px-1 py-0.5 text-[11px]">X-Integration-Key</code>.
          </p>
          <dl className="mt-3 space-y-2 text-xs text-muted">
            <div>
              <dt className="font-semibold text-ink">Event types</dt>
              <dd>booking.created, booking.updated, booking.cancelled</dd>
            </div>
            <div>
              <dt className="font-semibold text-ink">Required fields</dt>
              <dd>
                event_id, event_type, event_timestamp, source, external_booking_id, booking_date,
                arrival_date, departure_date, status, room_quantity, adr, market_segment,
                room_type, channel
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-ink">Outcomes</dt>
              <dd>
                processed, duplicate, stale, rejected. Rejected events are recorded and never
                overwrite imported CSV reservations.
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-ink">Rate limit</dt>
              <dd>Requests are limited per credential; a 429 includes Retry-After guidance.</dd>
            </div>
          </dl>
        </section>
      </div>

      <section className="rounded-lg border border-line bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-ink">Event history</h2>
            <p className="mt-1 text-xs text-muted">
              Last successful sync {formatDateTime(status?.last_successful_sync_at ?? null)} ·
              latest event {formatDateTime(status?.latest_event_at ?? null)}
            </p>
          </div>
          {canManage ? (
            <button
              className="rounded-md border border-line px-3 py-1.5 text-xs font-semibold text-ink hover:bg-canvas disabled:opacity-60"
              disabled={busy === "refresh"}
              onClick={refreshEvents}
              type="button"
            >
              {busy === "refresh" ? "Refreshing…" : "Refresh"}
            </button>
          ) : null}
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-line text-left text-xs">
            <thead className="bg-canvas uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-3 font-semibold">Event</th>
                <th className="px-4 py-3 font-semibold">Booking</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Event time</th>
                <th className="px-4 py-3 font-semibold">Message</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {!status || status.events.length === 0 ? (
                <tr>
                  <td className="px-4 py-8 text-center text-muted" colSpan={5}>
                    No inbound events yet.
                  </td>
                </tr>
              ) : (
                status.events.map((event) => (
                  <tr key={event.id}>
                    <td className="px-4 py-3">
                      <p className="font-mono text-[11px] text-ink">{event.event_id}</p>
                      <p className="mt-0.5 text-muted">
                        {event.event_type} · {event.source}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-muted">{event.external_booking_id}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-md border px-2 py-1 font-semibold capitalize ${eventStyles[event.status] ?? "border-line bg-canvas text-muted"}`}
                      >
                        {event.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted">{formatDateTime(event.event_timestamp)}</td>
                    <td className="max-w-[280px] px-4 py-3 text-muted">{event.message ?? "—"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
