"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import {
  ApiError,
  cancelReservation,
  createReservation,
  getReservation,
  updateReservation,
  type ReservationDetail,
  type ReservationListResponse,
  type ReservationSummary,
} from "@/lib/api";
import { formatDate, formatDateTime, formatMoneyExact, formatNumber } from "@/lib/format";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition placeholder:text-slate-400 focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

const statusStyles: Record<string, string> = {
  confirmed: "border-sky-200 bg-sky-50 text-sky-700",
  checked_in: "border-primary/20 bg-primary-soft text-primary",
  checked_out: "border-line bg-canvas text-muted",
  cancelled: "border-red-200 bg-red-50 text-red-700",
  no_show: "border-amber-200 bg-warning-soft text-warning",
};

const transitions: Record<string, string[]> = {
  confirmed: ["checked_in", "cancelled", "no_show"],
  checked_in: ["checked_out", "cancelled"],
  checked_out: [],
  cancelled: [],
  no_show: [],
};

const terminal = new Set(["checked_out", "cancelled", "no_show"]);

function statusLabel(status: string) {
  return status.replace(/_/g, " ");
}

type Draft = {
  booking_date: string;
  arrival_date: string;
  departure_date: string;
  status: string;
  room_quantity: string;
  adr: string;
  market_segment: string;
  room_type: string;
  channel: string;
  external_booking_id: string;
};

function today(offset = 0) {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

function draftFrom(reservation?: ReservationSummary): Draft {
  return {
    booking_date: reservation?.booking_date ?? today(),
    arrival_date: reservation?.arrival_date ?? today(1),
    departure_date: reservation?.departure_date ?? today(3),
    status: reservation?.status ?? "confirmed",
    room_quantity: String(reservation?.room_quantity ?? 1),
    adr: String(reservation?.adr ?? "100.00"),
    market_segment: reservation?.market_segment ?? "Leisure",
    room_type: reservation?.room_type ?? "Standard",
    channel: reservation?.channel ?? "Direct",
    external_booking_id: "",
  };
}

export function ReservationsWorkspace({
  hotelId,
  currency,
  canManage,
  initial,
  queryString,
}: {
  hotelId: string;
  currency: string;
  canManage: boolean;
  initial: ReservationListResponse | null;
  queryString: string;
}) {
  const router = useRouter();
  const [createOpen, setCreateOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>(draftFrom());
  const [detail, setDetail] = useState<ReservationDetail | null>(null);
  const [editing, setEditing] = useState(false);
  const [editDraft, setEditDraft] = useState<Draft>(draftFrom());
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Keep the table in step with the detail panel immediately after a write,
  // then let the refreshed server props become the source of truth again.
  // Store the prop we synced from so a refresh can replace local edits during
  // render instead of in an effect.
  const [itemsState, setItemsState] = useState(() => ({
    source: initial,
    items: initial?.items ?? [],
  }));
  if (itemsState.source !== initial) {
    setItemsState({ source: initial, items: initial?.items ?? [] });
  }
  const items = itemsState.items;

  function updateItems(updater: (previous: ReservationSummary[]) => ReservationSummary[]) {
    setItemsState((current) => ({ ...current, items: updater(current.items) }));
  }

  const page = initial?.page ?? 1;
  const pageSize = initial?.page_size ?? 25;
  const total = initial?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / pageSize));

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
      const created = await createReservation(accessToken, hotelId, {
        external_booking_id: draft.external_booking_id.trim() || null,
        booking_date: draft.booking_date,
        arrival_date: draft.arrival_date,
        departure_date: draft.departure_date,
        status: draft.status,
        room_quantity: Number(draft.room_quantity),
        adr: draft.adr.trim(),
        market_segment: draft.market_segment.trim(),
        room_type: draft.room_type.trim(),
        channel: draft.channel.trim(),
      });
      setDraft(draftFrom());
      setCreateOpen(false);
      setDetail(created);
      updateItems((previous) => [created, ...previous]);
      setNotice(`Reservation ${created.external_booking_id} created.`);
      router.refresh();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function handleStatus(reservation: ReservationSummary, status: string) {
    if (!status || status === reservation.status) return;
    setError(null);
    setNotice(null);
    setBusy(`status:${reservation.id}`);
    const accessToken = await token();
    if (!accessToken) return;
    try {
      const updated = await updateReservation(accessToken, hotelId, reservation.id, { status });
      updateItems((previous) =>
        previous.map((item) => (item.id === updated.id ? updated : item)),
      );
      setNotice(`Reservation ${updated.external_booking_id} is now ${statusLabel(updated.status)}.`);
      if (detail?.id === updated.id) setDetail(updated);
      router.refresh();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function handleCancel(reservation: ReservationSummary) {
    if (!window.confirm(`Cancel reservation ${reservation.external_booking_id}?`)) return;
    setError(null);
    setNotice(null);
    setBusy(`cancel:${reservation.id}`);
    const accessToken = await token();
    if (!accessToken) return;
    try {
      const updated = await cancelReservation(accessToken, hotelId, reservation.id);
      updateItems((previous) =>
        previous.map((item) => (item.id === updated.id ? updated : item)),
      );
      setNotice(`Reservation ${updated.external_booking_id} cancelled. History is preserved.`);
      if (detail?.id === updated.id) setDetail(updated);
      router.refresh();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function openDetail(reservation: ReservationSummary) {
    setError(null);
    setBusy(`detail:${reservation.id}`);
    setEditing(false);
    const accessToken = await token();
    if (!accessToken) return;
    try {
      const loaded = await getReservation(accessToken, hotelId, reservation.id);
      setDetail(loaded);
      setEditDraft(draftFrom(loaded));
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function handleSaveEdit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!detail) return;
    setError(null);
    setNotice(null);
    setBusy("edit");
    const accessToken = await token();
    if (!accessToken) return;
    try {
      const updated = await updateReservation(accessToken, hotelId, detail.id, {
        booking_date: editDraft.booking_date,
        arrival_date: editDraft.arrival_date,
        departure_date: editDraft.departure_date,
        status: editDraft.status,
        room_quantity: Number(editDraft.room_quantity),
        adr: editDraft.adr.trim(),
        market_segment: editDraft.market_segment.trim(),
        room_type: editDraft.room_type.trim(),
        channel: editDraft.channel.trim(),
      });
      setDetail(updated);
      setEditDraft(draftFrom(updated));
      updateItems((previous) =>
        previous.map((item) => (item.id === updated.id ? updated : item)),
      );
      setEditing(false);
      setNotice("Reservation updated. The audit trail records the change.");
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

      {canManage ? (
        <div className="rounded-lg border border-line bg-surface">
          <button
            className="flex w-full items-center justify-between px-5 py-4 text-left"
            onClick={() => setCreateOpen((open) => !open)}
            type="button"
          >
            <span>
              <span className="block text-sm font-semibold text-ink">Create reservation</span>
              <span className="mt-0.5 block text-xs text-muted">
                Manual reservations use the same validation as CSV imports and are audited.
              </span>
            </span>
            <span className="text-sm font-semibold text-primary">
              {createOpen ? "Close" : "New"}
            </span>
          </button>
          {createOpen ? (
            <form className="grid gap-3 border-t border-line px-5 py-4 sm:grid-cols-2 lg:grid-cols-3" onSubmit={handleCreate}>
              <label className="text-xs font-medium text-muted">
                Booking ID (optional)
                <input
                  className={inputClass}
                  onChange={(event) => setDraft({ ...draft, external_booking_id: event.target.value })}
                  placeholder="Generated when empty"
                  value={draft.external_booking_id}
                />
              </label>
              {(
                [
                  ["booking_date", "Booking date"],
                  ["arrival_date", "Arrival"],
                  ["departure_date", "Departure"],
                ] as const
              ).map(([key, label]) => (
                <label className="text-xs font-medium text-muted" key={key}>
                  {label}
                  <input
                    className={inputClass}
                    onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
                    type="date"
                    value={draft[key]}
                  />
                </label>
              ))}
              <label className="text-xs font-medium text-muted">
                Rooms
                <input
                  className={inputClass}
                  min={1}
                  max={1000}
                  onChange={(event) => setDraft({ ...draft, room_quantity: event.target.value })}
                  type="number"
                  value={draft.room_quantity}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                ADR ({currency})
                <input
                  autoComplete="off"
                  className={inputClass}
                  inputMode="decimal"
                  onChange={(event) => setDraft({ ...draft, adr: event.target.value })}
                  placeholder="0.00"
                  type="text"
                  value={draft.adr}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Market segment
                <input
                  className={inputClass}
                  onChange={(event) => setDraft({ ...draft, market_segment: event.target.value })}
                  value={draft.market_segment}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Room type
                <input
                  className={inputClass}
                  onChange={(event) => setDraft({ ...draft, room_type: event.target.value })}
                  value={draft.room_type}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Channel
                <input
                  className={inputClass}
                  onChange={(event) => setDraft({ ...draft, channel: event.target.value })}
                  value={draft.channel}
                />
              </label>
              <div className="flex items-end">
                <button
                  className="w-full rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-60"
                  disabled={busy === "create"}
                  type="submit"
                >
                  {busy === "create" ? "Creating…" : "Create reservation"}
                </button>
              </div>
            </form>
          ) : null}
        </div>
      ) : null}

      <div className="overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="min-w-full divide-y divide-line text-left text-sm">
          <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
            <tr>
              <th className="px-4 py-3 font-semibold">Reservation</th>
              <th className="px-4 py-3 font-semibold">Stay</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 text-right font-semibold">Rooms</th>
              <th className="px-4 py-3 text-right font-semibold">ADR</th>
              <th className="px-4 py-3 font-semibold">Segment / channel</th>
              <th className="px-4 py-3 font-semibold">Source</th>
              <th className="px-4 py-3 text-right font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {items.length === 0 ? (
              <tr>
                <td className="px-4 py-10 text-center text-sm text-muted" colSpan={8}>
                  No reservations match the current filters.
                </td>
              </tr>
            ) : (
              items.map((reservation) => (
                <tr className="align-top" key={reservation.id}>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-ink">{reservation.external_booking_id}</p>
                    <p className="mt-0.5 text-xs text-muted">
                      {reservation.room_type} · booked {formatDate(reservation.booking_date)}
                    </p>
                  </td>
                  <td className="px-4 py-3 text-xs text-muted">
                    {formatDate(reservation.arrival_date)} → {formatDate(reservation.departure_date)}
                  </td>
                  <td className="px-4 py-3">
                    {canManage && !terminal.has(reservation.status) ? (
                      <select
                        className={`rounded-md border px-2 py-1 text-xs font-semibold capitalize ${statusStyles[reservation.status] ?? "border-line bg-canvas text-muted"}`}
                        disabled={busy === `status:${reservation.id}`}
                        onChange={(event) => handleStatus(reservation, event.target.value)}
                        value={reservation.status}
                      >
                        {[reservation.status, ...transitions[reservation.status] ?? []].map((status) => (
                          <option key={status} value={status}>
                            {statusLabel(status)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span
                        className={`inline-flex rounded-md border px-2 py-1 text-xs font-semibold capitalize ${statusStyles[reservation.status] ?? "border-line bg-canvas text-muted"}`}
                      >
                        {statusLabel(reservation.status)}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-ink">
                    {formatNumber(reservation.room_quantity)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-ink">
                    {formatMoneyExact(reservation.adr, reservation.currency)}
                  </td>
                  <td className="px-4 py-3 text-xs text-muted">
                    {reservation.market_segment}
                    <span className="block">{reservation.channel}</span>
                  </td>
                  <td className="px-4 py-3 text-xs text-muted">
                    {reservation.source.replace(/_/g, " ")}
                    {reservation.last_event_source ? (
                      <span className="block">sync: {reservation.last_event_source}</span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-2">
                      <button
                        className="rounded-md border border-line px-2.5 py-1.5 text-xs font-semibold text-ink hover:bg-canvas"
                        disabled={busy === `detail:${reservation.id}`}
                        onClick={() => openDetail(reservation)}
                        type="button"
                      >
                        Detail
                      </button>
                      {canManage && !terminal.has(reservation.status) ? (
                        <button
                          className="rounded-md border border-red-200 px-2.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50 disabled:opacity-60"
                          disabled={busy === `cancel:${reservation.id}`}
                          onClick={() => handleCancel(reservation)}
                          type="button"
                        >
                          Cancel
                        </button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
        <span>
          Page {page} of {pages} · {formatNumber(total)} reservations
        </span>
        <div className="flex gap-2">
          <button
            className="rounded-md border border-line px-3 py-1.5 font-semibold text-ink hover:bg-canvas"
            onClick={() => {
              setError(null);
              setNotice(null);
              router.refresh();
            }}
            type="button"
          >
            Refresh
          </button>
          <a
            aria-disabled={page <= 1}
            className={`rounded-md border border-line px-3 py-1.5 font-semibold ${page <= 1 ? "pointer-events-none opacity-50" : "bg-surface text-ink hover:bg-canvas"}`}
            href={`?${queryString ? `${queryString}&` : ""}page=${Math.max(1, page - 1)}`}
          >
            Previous
          </a>
          <a
            aria-disabled={page >= pages}
            className={`rounded-md border border-line px-3 py-1.5 font-semibold ${page >= pages ? "pointer-events-none opacity-50" : "bg-surface text-ink hover:bg-canvas"}`}
            href={`?${queryString ? `${queryString}&` : ""}page=${Math.min(pages, page + 1)}`}
          >
            Next
          </a>
        </div>
      </div>

      {detail ? (
        <section className="rounded-lg border border-line bg-surface">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
                Reservation detail
              </p>
              <h2 className="mt-1 text-lg font-semibold text-ink">
                {detail.external_booking_id}
              </h2>
              <p className="mt-1 text-xs text-muted">
                Version {detail.version} · updated {formatDateTime(detail.updated_at)} · source{" "}
                {detail.source.replace(/_/g, " ")}
              </p>
            </div>
            <div className="flex gap-2">
              {canManage && !terminal.has(detail.status) ? (
                <button
                  className="rounded-md border border-line px-3 py-1.5 text-xs font-semibold text-ink hover:bg-canvas"
                  onClick={() => setEditing((value) => !value)}
                  type="button"
                >
                  {editing ? "Stop editing" : "Edit"}
                </button>
              ) : null}
              <button
                className="rounded-md border border-line px-3 py-1.5 text-xs font-semibold text-muted hover:bg-canvas"
                onClick={() => {
                  setDetail(null);
                  setEditing(false);
                }}
                type="button"
              >
                Close
              </button>
            </div>
          </div>

          {editing && canManage ? (
            <form className="grid gap-3 border-b border-line px-5 py-4 sm:grid-cols-2 lg:grid-cols-3" onSubmit={handleSaveEdit}>
              {(
                [
                  ["booking_date", "Booking date"],
                  ["arrival_date", "Arrival"],
                  ["departure_date", "Departure"],
                ] as const
              ).map(([key, label]) => (
                <label className="text-xs font-medium text-muted" key={key}>
                  {label}
                  <input
                    className={inputClass}
                    onChange={(event) => setEditDraft({ ...editDraft, [key]: event.target.value })}
                    type="date"
                    value={editDraft[key]}
                  />
                </label>
              ))}
              <label className="text-xs font-medium text-muted">
                Status
                <select
                  className={inputClass}
                  onChange={(event) => setEditDraft({ ...editDraft, status: event.target.value })}
                  value={editDraft.status}
                >
                  {[detail.status, ...transitions[detail.status] ?? []].map((status) => (
                    <option key={status} value={status}>
                      {statusLabel(status)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-xs font-medium text-muted">
                Rooms
                <input
                  className={inputClass}
                  min={1}
                  max={1000}
                  onChange={(event) => setEditDraft({ ...editDraft, room_quantity: event.target.value })}
                  type="number"
                  value={editDraft.room_quantity}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                ADR ({detail.currency})
                <input
                  autoComplete="off"
                  className={inputClass}
                  inputMode="decimal"
                  onChange={(event) => setEditDraft({ ...editDraft, adr: event.target.value })}
                  placeholder="0.00"
                  type="text"
                  value={editDraft.adr}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Market segment
                <input
                  className={inputClass}
                  onChange={(event) => setEditDraft({ ...editDraft, market_segment: event.target.value })}
                  value={editDraft.market_segment}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Room type
                <input
                  className={inputClass}
                  onChange={(event) => setEditDraft({ ...editDraft, room_type: event.target.value })}
                  value={editDraft.room_type}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Channel
                <input
                  className={inputClass}
                  onChange={(event) => setEditDraft({ ...editDraft, channel: event.target.value })}
                  value={editDraft.channel}
                />
              </label>
              <div className="flex items-end">
                <button
                  className="w-full rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-60"
                  disabled={busy === "edit"}
                  type="submit"
                >
                  {busy === "edit" ? "Saving…" : "Save changes"}
                </button>
              </div>
            </form>
          ) : null}

          <div className="grid gap-4 px-5 py-4 sm:grid-cols-2">
            <div className="space-y-1 text-sm text-muted">
              <p>
                Stay: {formatDate(detail.arrival_date)} → {formatDate(detail.departure_date)}
              </p>
              <p>
                Rooms: {formatNumber(detail.room_quantity)} · ADR{" "}
                {formatMoneyExact(detail.adr, detail.currency)}
              </p>
              <p>
                Segment: {detail.market_segment} · Channel: {detail.channel}
              </p>
              <p>Status: {statusLabel(detail.status)}</p>
              <p>Data label: {detail.data_label}</p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                Audit history
              </p>
              <ul className="mt-2 space-y-2">
                {detail.audit.length === 0 ? (
                  <li className="text-xs text-muted">No recorded changes yet.</li>
                ) : (
                  detail.audit.map((entry) => (
                    <li className="rounded-md border border-line bg-canvas px-3 py-2 text-xs" key={entry.id}>
                      <p className="font-semibold text-ink">{entry.summary}</p>
                      <p className="mt-0.5 text-muted">
                        {entry.actor_type}
                        {entry.actor_label ? ` · ${entry.actor_label}` : ""} ·{" "}
                        {formatDateTime(entry.created_at)}
                      </p>
                    </li>
                  ))
                )}
              </ul>
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}
