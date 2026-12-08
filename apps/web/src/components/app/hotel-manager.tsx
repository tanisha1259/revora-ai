"use client";

import Link from "next/link";
import { useState } from "react";

import { HotelForm } from "@/components/app/hotel-form";
import { ArrowIcon, PlusIcon } from "@/components/icons";
import type { HotelSummary } from "@/lib/api";
import { formatNumber } from "@/lib/format";

export function HotelManager({
  hotels,
  organizationId,
  canManage,
}: {
  hotels: HotelSummary[];
  organizationId: string;
  canManage: boolean;
}) {
  const [creating, setCreating] = useState(false);
  const active = hotels.filter((hotel) => hotel.is_active);
  const rooms = active.reduce((total, hotel) => total + hotel.room_capacity, 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Portfolio
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Hotels</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Properties define the reporting timezone, currency, and room inventory used by
            revenue analytics.
          </p>
        </div>
        {canManage ? (
          <button
            className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover"
            onClick={() => setCreating((open) => !open)}
            type="button"
          >
            <PlusIcon className="h-4 w-4" />
            {creating ? "Close form" : "New hotel"}
          </button>
        ) : (
          <span className="inline-flex w-fit items-center rounded border border-line bg-surface px-2.5 py-1 text-xs text-muted">
            Read-only access
          </span>
        )}
      </div>

      <div className="grid grid-cols-3 gap-px overflow-hidden rounded-lg border border-line bg-line">
        {[
          ["Properties", formatNumber(hotels.length)],
          ["Active", formatNumber(active.length)],
          ["Rooms online", formatNumber(rooms)],
        ].map(([label, value]) => (
          <div className="bg-surface px-5 py-4" key={label}>
            <p className="text-xs font-medium text-muted">{label}</p>
            <p className="tabular mt-1.5 text-xl font-semibold text-ink">{value}</p>
          </div>
        ))}
      </div>

      {creating && canManage ? (
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Create a hotel</h2>
            <p className="mt-1 text-xs text-muted">
              Room capacity and currency drive occupancy and revenue calculations.
            </p>
          </div>
          <div className="px-5 py-5">
            <HotelForm
              organizationId={organizationId}
              onSaved={() => setCreating(false)}
            />
          </div>
        </section>
      ) : null}

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Properties</h2>
          {hotels.length ? (
            <span className="text-xs text-muted">
              {formatNumber(hotels.length)} total
            </span>
          ) : null}
        </div>

        {hotels.length === 0 ? (
          <div className="px-5 py-14 text-center">
            <p className="text-sm font-medium text-ink">No hotels yet</p>
            <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-muted">
              Add a property to configure room inventory. Booking imports and analytics become
              available once a hotel exists.
            </p>
            {canManage ? (
              <button
                className="mt-4 inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover"
                onClick={() => setCreating(true)}
                type="button"
              >
                <PlusIcon className="h-4 w-4" />
                Create the first hotel
              </button>
            ) : (
              <p className="mt-3 text-xs text-muted">
                Ask an owner or admin to create the first property.
              </p>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Hotel</th>
                  <th className="px-5 py-2.5 font-medium">Location</th>
                  <th className="px-5 py-2.5 font-medium">Timezone</th>
                  <th className="px-5 py-2.5 text-right font-medium">Rooms</th>
                  <th className="px-5 py-2.5 font-medium">Currency</th>
                  <th className="px-5 py-2.5 font-medium">Status</th>
                  <th className="px-5 py-2.5 text-right font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {hotels.map((hotel) => (
                  <tr className="hover:bg-canvas/60" key={hotel.id}>
                    <td className="px-5 py-3">
                      <Link
                        className="font-medium text-ink hover:text-primary"
                        href={`/dashboard/hotels/${hotel.id}`}
                      >
                        {hotel.name}
                      </Link>
                    </td>
                    <td className="px-5 py-3 text-muted">{hotel.location}</td>
                    <td className="px-5 py-3 text-muted">{hotel.timezone}</td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatNumber(hotel.room_capacity)}
                    </td>
                    <td className="tabular px-5 py-3 text-muted">{hotel.currency}</td>
                    <td className="px-5 py-3">
                      <span
                        className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${
                          hotel.is_active
                            ? "border-primary/20 bg-primary-soft text-primary"
                            : "border-line bg-canvas text-muted"
                        }`}
                      >
                        {hotel.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
                        href={`/dashboard/hotels/${hotel.id}`}
                      >
                        Manage
                        <ArrowIcon className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
