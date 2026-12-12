"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import {
  DEMO_CANCELLATION_RISK,
  DEMO_CONVERSATION,
  DEMO_FORECAST,
  DEMO_HOTEL,
  DEMO_PRICING,
  DEMO_RESERVATIONS,
  computeKpis,
  nextDemoId,
  type DemoReservation,
} from "@/lib/demo-fixtures";
import { formatMoneyExact, formatNumber, formatPercent } from "@/lib/format";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

const bandStyles = {
  high: "border-red-200 bg-red-50 text-red-700",
  medium: "border-amber-200 bg-warning-soft text-warning",
  low: "border-primary/20 bg-primary-soft text-primary",
};

export function DemoExperience() {
  const [reservations, setReservations] = useState<DemoReservation[]>(DEMO_RESERVATIONS);
  const [form, setForm] = useState({
    arrival: "2026-06-16",
    departure: "2026-06-19",
    rooms: "2",
    adr: "180",
    segment: "Leisure",
  });
  const [notice, setNotice] = useState<string | null>(null);

  const kpis = useMemo(() => computeKpis(reservations), [reservations]);

  function createReservation(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const rooms = Number(form.rooms);
    const adr = Number(form.adr);
    if (!form.arrival || !form.departure || form.departure <= form.arrival) {
      setNotice("Choose a departure date after the arrival date.");
      return;
    }
    if (rooms < 1 || adr < 0) {
      setNotice("Rooms must be at least 1 and ADR cannot be negative.");
      return;
    }
    const id = nextDemoId(reservations);
    setReservations((current) => [
      {
        id: `demo-${id}`,
        externalId: `HV-${id}`,
        arrival: form.arrival,
        departure: form.departure,
        status: "confirmed",
        rooms,
        adr,
        segment: form.segment,
        roomType: "Standard",
        channel: "Demo direct",
      },
      ...current,
    ]);
    setNotice(`Simulated reservation HV-${id} added locally. Booked KPIs updated.`);
  }

  function cancelReservation(id: string) {
    setReservations((current) =>
      current.map((reservation) =>
        reservation.id === id ? { ...reservation, status: "cancelled" } : reservation,
      ),
    );
    setNotice("Simulated reservation cancelled locally. History and KPIs updated.");
  }

  function reset() {
    setReservations(DEMO_RESERVATIONS);
    setNotice("Demo reset to the bundled fixture set.");
  }

  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
          <Link className="text-sm font-semibold tracking-tight text-ink" href="/">
            Revora AI
          </Link>
          <div className="flex items-center gap-3 text-sm">
            <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-amber-900">
              Demo · simulated
            </span>
            <Link
              className="rounded-md border border-line px-3 py-1.5 font-semibold text-ink hover:bg-canvas"
              href="/login"
            >
              Sign in
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-5 py-8">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Public product tour
          </p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight text-ink">
            {DEMO_HOTEL.name}
          </h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">
            {DEMO_HOTEL.location} · {DEMO_HOTEL.roomCapacity} rooms · {DEMO_HOTEL.currency} ·
            simulated window {DEMO_HOTEL.windowStart} to {DEMO_HOTEL.windowEnd}. Every figure is
            bundled, deterministic, and precomputed. No database, private data, training job, or
            language model is used.
          </p>
        </div>

        {notice ? (
          <div className="rounded-md border border-primary/20 bg-primary-soft px-4 py-3 text-sm text-primary">
            {notice}
          </div>
        ) : null}

        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Realized occupancy", formatPercent(kpis.realizedOccupancy)],
            ["Booked occupancy", formatPercent(kpis.bookedOccupancy)],
            ["Booked ADR", formatMoneyExact(kpis.bookedAdr, DEMO_HOTEL.currency)],
            ["Booked RevPAR", formatMoneyExact(kpis.bookedRevpar, DEMO_HOTEL.currency)],
          ].map(([label, value]) => (
            <div className="rounded-lg border border-line bg-surface px-4 py-3" key={label}>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-ink">{value}</p>
            </div>
          ))}
        </section>

        <section className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
          <div className="rounded-lg border border-line bg-surface">
            <div className="border-b border-line px-5 py-4">
              <h2 className="text-sm font-semibold text-ink">Simulated reservations</h2>
              <p className="mt-1 text-xs text-muted">
                Create or cancel a booking locally. Realized metrics exclude cancelled and no-show
                stays; booked metrics include confirmed stays.
              </p>
            </div>
            <form className="grid gap-3 border-b border-line px-5 py-4 sm:grid-cols-2 lg:grid-cols-5" onSubmit={createReservation}>
              <label className="text-xs font-medium text-muted">
                Arrival
                <input
                  className={inputClass}
                  onChange={(event) => setForm({ ...form, arrival: event.target.value })}
                  type="date"
                  value={form.arrival}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Departure
                <input
                  className={inputClass}
                  onChange={(event) => setForm({ ...form, departure: event.target.value })}
                  type="date"
                  value={form.departure}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                Rooms
                <input
                  className={inputClass}
                  min={1}
                  onChange={(event) => setForm({ ...form, rooms: event.target.value })}
                  type="number"
                  value={form.rooms}
                />
              </label>
              <label className="text-xs font-medium text-muted">
                ADR
                <input
                  className={inputClass}
                  min={0}
                  onChange={(event) => setForm({ ...form, adr: event.target.value })}
                  type="number"
                  value={form.adr}
                />
              </label>
              <div className="flex items-end">
                <button
                  className="w-full rounded-md bg-primary px-3 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
                  type="submit"
                >
                  Add booking
                </button>
              </div>
            </form>
            <ul className="max-h-[360px] divide-y divide-line overflow-y-auto">
              {reservations.map((reservation) => (
                <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-3" key={reservation.id}>
                  <div>
                    <p className="text-sm font-semibold text-ink">{reservation.externalId}</p>
                    <p className="mt-0.5 text-xs text-muted">
                      {reservation.arrival} → {reservation.departure} · {reservation.rooms} rooms ·{" "}
                      {formatMoneyExact(reservation.adr, DEMO_HOTEL.currency)} ·{" "}
                      {reservation.segment}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-md border border-line bg-canvas px-2 py-1 text-xs font-semibold capitalize text-muted">
                      {reservation.status.replace(/_/g, " ")}
                    </span>
                    {reservation.status !== "cancelled" && reservation.status !== "checked_out" ? (
                      <button
                        className="rounded-md border border-red-200 px-2.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50"
                        onClick={() => cancelReservation(reservation.id)}
                        type="button"
                      >
                        Cancel
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
            <div className="border-t border-line px-5 py-3">
              <button
                className="text-xs font-semibold text-muted underline hover:text-ink"
                onClick={reset}
                type="button"
              >
                Reset demo fixtures
              </button>
            </div>
          </div>

          <div className="space-y-4">
            <section className="rounded-lg border border-line bg-surface px-5 py-4">
              <h2 className="text-sm font-semibold text-ink">Demand forecast · precomputed</h2>
              <p className="mt-1 text-xs text-muted">
                Simulated forecast compared with a seasonal-naive baseline.
              </p>
              <ul className="mt-3 space-y-1.5">
                {DEMO_FORECAST.slice(0, 8).map((point) => (
                  <li className="flex items-center gap-2 text-xs" key={point.date}>
                    <span className="w-16 text-muted">{point.date.slice(5)}</span>
                    <span className="h-2 flex-1 rounded bg-canvas">
                      <span
                        className="block h-2 rounded bg-primary"
                        style={{ width: `${Math.round(point.forecast * 100)}%` }}
                      />
                    </span>
                    <span className="w-10 text-right font-semibold tabular-nums text-ink">
                      {formatPercent(point.forecast, 0)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="rounded-lg border border-line bg-surface px-5 py-4">
              <h2 className="text-sm font-semibold text-ink">Cancellation risk · precomputed</h2>
              <ul className="mt-3 space-y-2">
                {DEMO_CANCELLATION_RISK.map((row) => (
                  <li className="flex items-center justify-between text-xs" key={row.booking}>
                    <span className="text-muted">
                      {row.booking} · {row.arrival}
                    </span>
                    <span
                      className={`rounded-md border px-2 py-1 font-semibold capitalize ${bandStyles[row.band]}`}
                    >
                      {row.band} · {formatPercent(row.risk, 0)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </section>

        <section className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-lg border border-line bg-surface">
            <div className="border-b border-line px-5 py-4">
              <h2 className="text-sm font-semibold text-ink">Pricing recommendations · simulated</h2>
              <p className="mt-1 text-xs text-muted">
                Advisory and capacity-constrained. No guaranteed uplift is claimed.
              </p>
            </div>
            <ul className="divide-y divide-line">
              {DEMO_PRICING.map((row) => (
                <li className="px-5 py-3 text-xs" key={`${row.date}-${row.roomType}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-ink">
                      {row.date} · {row.roomType}
                    </span>
                    <span className="tabular-nums text-ink">
                      {formatMoneyExact(row.baseline, DEMO_HOTEL.currency)} →{" "}
                      <strong>{formatMoneyExact(row.recommended, DEMO_HOTEL.currency)}</strong>
                    </span>
                  </div>
                  <p className="mt-1 text-muted">{row.reason}</p>
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-lg border border-line bg-surface">
            <div className="border-b border-line px-5 py-4">
              <h2 className="text-sm font-semibold text-ink">Example AI conversation · simulated</h2>
              <p className="mt-1 text-xs text-muted">
                Example response only. The demo never calls a language model.
              </p>
            </div>
            <ul className="space-y-3 px-5 py-4">
              {DEMO_CONVERSATION.map((message, index) => (
                <li
                  className={`rounded-md border px-3 py-2 text-xs leading-5 ${
                    message.role === "user"
                      ? "border-line bg-canvas text-ink"
                      : "border-primary/20 bg-primary-soft text-primary"
                  }`}
                  key={`${message.role}-${index}`}
                >
                  <p className="text-[10px] font-semibold uppercase tracking-wide opacity-70">
                    {message.role}
                  </p>
                  <p className="mt-1">{message.text}</p>
                  {"evidence" in message && message.evidence ? (
                    <ul className="mt-2 list-disc space-y-0.5 pl-4 opacity-80">
                      {message.evidence.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ) : null}
                  {"approval" in message && message.approval ? (
                    <p className="mt-2 rounded border border-primary/20 bg-white px-2 py-1 font-semibold">
                      {message.approval}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="rounded-lg border border-line bg-surface px-5 py-4 text-xs text-muted">
          <p className="text-sm font-semibold text-ink">What this demo does not do</p>
          <p className="mt-1 leading-5">
            It does not authenticate, write to a database, train a model, generate a live pricing
            run, call the assistant, or read any hotel&apos;s private data. Interactive changes live
            only in this browser tab. Booked room nights {formatNumber(kpis.bookedRoomNights)} and
            cancellation rate {formatPercent(kpis.cancellationRate)} reflect the current simulated
            list.
          </p>
        </section>
      </main>
    </div>
  );
}
