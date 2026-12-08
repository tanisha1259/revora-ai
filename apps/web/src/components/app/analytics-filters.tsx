"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { CalendarIcon } from "@/components/icons";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

function iso(date: Date) {
  return date.toISOString().slice(0, 10);
}

function daysAgo(days: number) {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - days);
  return iso(date);
}

export function AnalyticsFilters({
  hotels,
  hotelId,
  start,
  end,
}: {
  hotels: { id: string; name: string; currency: string }[];
  hotelId: string;
  start: string;
  end: string;
}) {
  const router = useRouter();
  const [values, setValues] = useState({ hotelId, start, end });
  const [error, setError] = useState<string | null>(null);

  function navigate(next: { hotelId: string; start: string; end: string }) {
    if (next.start > next.end) {
      setError("The start date must be on or before the end date.");
      return;
    }
    setError(null);
    const query = new URLSearchParams({
      hotel: next.hotelId,
      start: next.start,
      end: next.end,
    });
    router.push(`/dashboard/analytics?${query}`);
  }

  const quickRanges = [
    { label: "30 days", start: daysAgo(29), end: iso(new Date()) },
    { label: "90 days", start: daysAgo(89), end: iso(new Date()) },
    { label: "12 months", start: daysAgo(364), end: iso(new Date()) },
  ];

  return (
    <div className="rounded-lg border border-line bg-surface">
      <form
        className="flex flex-col gap-4 px-5 py-4 lg:flex-row lg:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          navigate(values);
        }}
      >
        <div className="min-w-0 flex-1">
          <label className="text-xs font-medium text-muted" htmlFor="analytics-hotel">
            Hotel
          </label>
          <select
            className={inputClass}
            id="analytics-hotel"
            onChange={(event) =>
              setValues((current) => ({ ...current, hotelId: event.target.value }))
            }
            value={values.hotelId}
          >
            {hotels.map((hotel) => (
              <option key={hotel.id} value={hotel.id}>
                {hotel.name} · {hotel.currency}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:w-auto">
          <div>
            <label className="text-xs font-medium text-muted" htmlFor="analytics-start">
              Start date
            </label>
            <input
              className={inputClass}
              id="analytics-start"
              max={values.end}
              onChange={(event) =>
                setValues((current) => ({ ...current, start: event.target.value }))
              }
              type="date"
              value={values.start}
            />
          </div>
          <div>
            <label className="text-xs font-medium text-muted" htmlFor="analytics-end">
              End date
            </label>
            <input
              className={inputClass}
              id="analytics-end"
              min={values.start}
              onChange={(event) =>
                setValues((current) => ({ ...current, end: event.target.value }))
              }
              type="date"
              value={values.end}
            />
          </div>
        </div>
        <button
          className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover"
          type="submit"
        >
          <CalendarIcon className="h-4 w-4" />
          Apply
        </button>
      </form>
      <div className="flex flex-wrap items-center gap-2 border-t border-line bg-canvas px-5 py-2.5">
        <span className="mr-1 text-xs text-muted">Quick range</span>
        {quickRanges.map((range) => (
          <button
            className="rounded border border-line bg-surface px-2 py-1 text-xs font-medium text-muted transition hover:border-line-strong hover:text-ink"
            key={range.label}
            onClick={() =>
              navigate({ hotelId: values.hotelId, start: range.start, end: range.end })
            }
            type="button"
          >
            Last {range.label}
          </button>
        ))}
        {error ? (
          <span className="text-xs text-red-700" role="alert">
            {error}
          </span>
        ) : null}
      </div>
    </div>
  );
}
