"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  ApiError,
  createHotel,
  updateHotel,
  type HotelSummary,
} from "@/lib/api";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";
import { filterTimezones } from "@/lib/timezones";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2.5 text-sm text-ink shadow-sm transition placeholder:text-slate-400 focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

function isValidTimezone(zone: string): boolean {
  try {
    new Intl.DateTimeFormat("en", { timeZone: zone }).format();
    return true;
  } catch {
    return false;
  }
}

export function HotelForm({
  hotel,
  organizationId,
  onSaved,
  submitLabel,
}: {
  hotel?: HotelSummary;
  organizationId?: string;
  onSaved?: () => void;
  submitLabel?: string;
}) {
  const router = useRouter();
  const editing = Boolean(hotel);
  const [values, setValues] = useState({
    name: hotel?.name ?? "",
    location: hotel?.location ?? "",
    timezone: hotel?.timezone ?? "",
    currency: hotel?.currency ?? "",
    room_capacity: hotel ? String(hotel.room_capacity) : "",
    is_active: hotel?.is_active ?? true,
  });
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [timezoneOpen, setTimezoneOpen] = useState(false);
  const timezoneOptions = filterTimezones(values.timezone);

  function update<K extends keyof typeof values>(key: K, value: (typeof values)[K]) {
    setValues((current) => ({ ...current, [key]: value }));
    setSuccess(null);
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccess(null);

    const name = values.name.trim();
    const location = values.location.trim();
    const timezone = values.timezone.trim();
    const currency = values.currency.trim().toUpperCase();
    const roomCapacity = Number(values.room_capacity);

    if (!name || name.length > 120) {
      setError("Enter a hotel name of 1 to 120 characters.");
      return;
    }
    if (!location || location.length > 160) {
      setError("Enter a location of 1 to 160 characters.");
      return;
    }
    if (!timezone || !isValidTimezone(timezone)) {
      setError("Choose a valid IANA timezone, for example Asia/Kolkata.");
      return;
    }
    if (!/^[A-Z]{3}$/.test(currency)) {
      setError("Use a three-letter ISO currency code, for example EUR.");
      return;
    }
    if (!Number.isInteger(roomCapacity) || roomCapacity < 1 || roomCapacity > 10000) {
      setError("Room capacity must be a whole number between 1 and 10,000.");
      return;
    }
    if (!editing && !organizationId) {
      setError("The organization could not be resolved. Reload the page.");
      return;
    }

    setLoading(true);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }

    try {
      if (hotel) {
        await updateHotel(session.access_token, hotel.id, {
          name,
          location,
          timezone,
          currency,
          room_capacity: roomCapacity,
          is_active: values.is_active,
        });
        setSuccess("Hotel details saved.");
      } else {
        await createHotel(session.access_token, {
          organization_id: organizationId as string,
          name,
          location,
          timezone,
          currency,
          room_capacity: roomCapacity,
          is_active: values.is_active,
        });
        setValues({
          name: "",
          location: "",
          timezone: "",
          currency: "",
          room_capacity: "",
          is_active: true,
        });
        setSuccess("Hotel created.");
        onSaved?.();
      }
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error ? caught.message : "The hotel could not be saved.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit} noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="text-sm font-medium text-ink" htmlFor="hotel-name">
            Hotel name
          </label>
          <input
            className={inputClass}
            id="hotel-name"
            maxLength={120}
            onChange={(event) => update("name", event.target.value)}
            placeholder="Harbor House London"
            required
            value={values.name}
          />
        </div>
        <div>
          <label className="text-sm font-medium text-ink" htmlFor="hotel-location">
            Location
          </label>
          <input
            className={inputClass}
            id="hotel-location"
            maxLength={160}
            onChange={(event) => update("location", event.target.value)}
            placeholder="London, United Kingdom"
            required
            value={values.location}
          />
        </div>
        <div>
          <label className="text-sm font-medium text-ink" htmlFor="hotel-timezone">
            Reporting timezone
          </label>
          <div className="relative">
            <input
              aria-autocomplete="list"
              aria-controls="hotel-timezone-options"
              aria-expanded={timezoneOpen}
              autoComplete="off"
              className={inputClass}
              id="hotel-timezone"
              maxLength={64}
              onChange={(event) => {
                update("timezone", event.target.value);
                setTimezoneOpen(true);
              }}
              onBlur={() => setTimezoneOpen(false)}
              onFocus={() => setTimezoneOpen(true)}
              placeholder="Search all IANA zones, e.g. Asia/Kolkata"
              required
              role="combobox"
              spellCheck={false}
              value={values.timezone}
            />
            {timezoneOpen ? (
              <ul
                className="absolute z-20 mt-1 max-h-56 w-full overflow-auto rounded-md border border-line bg-surface py-1 shadow-lg"
                id="hotel-timezone-options"
                role="listbox"
              >
                {timezoneOptions.length === 0 ? (
                  <li className="px-3 py-2 text-xs text-muted">
                    No matching zone. Enter a valid IANA timezone.
                  </li>
                ) : (
                  timezoneOptions.map((zone) => (
                    <li key={zone}>
                      <button
                        aria-selected={values.timezone === zone}
                        className="block w-full px-3 py-1.5 text-left text-sm text-ink hover:bg-primary-soft hover:text-primary"
                        onMouseDown={(event) => {
                          event.preventDefault();
                          update("timezone", zone);
                          setTimezoneOpen(false);
                        }}
                        role="option"
                        type="button"
                      >
                        {zone}
                      </button>
                    </li>
                  ))
                )}
              </ul>
            ) : null}
          </div>
          <p className="mt-1.5 text-[11px] text-muted">
            Search the full global IANA list by city or region, including Asia/Kolkata.
          </p>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-sm font-medium text-ink" htmlFor="hotel-currency">
              Currency
            </label>
            <input
              className={`${inputClass} uppercase`}
              id="hotel-currency"
              maxLength={3}
              onChange={(event) => update("currency", event.target.value)}
              placeholder="EUR"
              required
              value={values.currency}
            />
          </div>
          <div>
            <label className="text-sm font-medium text-ink" htmlFor="hotel-rooms">
              Rooms
            </label>
            <input
              className={inputClass}
              id="hotel-rooms"
              max={10000}
              min={1}
              onChange={(event) => update("room_capacity", event.target.value)}
              placeholder="120"
              required
              type="number"
              value={values.room_capacity}
            />
          </div>
        </div>
      </div>

      <label className="flex items-center gap-2.5 text-sm text-ink">
        <input
          checked={values.is_active}
          className="h-4 w-4 rounded border-line-strong text-primary focus:ring-primary/20"
          onChange={(event) => update("is_active", event.target.checked)}
          type="checkbox"
        />
        Property is active
      </label>

      <p className="text-xs leading-5 text-muted">
        Currency cannot change after bookings are imported. Occupancy uses this room count for
        every reporting date.
      </p>

      {error ? (
        <p
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          role="alert"
        >
          {error}
        </p>
      ) : null}
      {success ? (
        <p className="rounded-md border border-primary/20 bg-primary-soft px-3 py-2 text-sm text-primary">
          {success}
        </p>
      ) : null}

      <div className="flex items-center gap-3">
        <button
          className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
          disabled={loading}
          type="submit"
        >
          {loading
            ? "Saving…"
            : submitLabel ?? (editing ? "Save changes" : "Create hotel")}
        </button>
        {!editing ? (
          <span className="text-xs text-muted">
            You can import bookings as soon as the hotel exists.
          </span>
        ) : null}
      </div>
    </form>
  );
}
