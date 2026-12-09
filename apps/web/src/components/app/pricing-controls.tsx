"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  ApiError,
  generatePricing,
  type PricingConstraints,
} from "@/lib/api";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

export function PricingControls({
  hotelId,
  horizon,
  canManage,
  initial,
  hasRun,
}: {
  hotelId: string;
  horizon: number;
  canManage: boolean;
  initial: PricingConstraints;
  hasRun: boolean;
}) {
  const router = useRouter();
  const [minRate, setMinRate] = useState(String(initial.min_rate));
  const [maxRate, setMaxRate] = useState(String(initial.max_rate));
  const [maxChange, setMaxChange] = useState(String(initial.max_change_pct));
  const [elasticity, setElasticity] = useState(String(initial.elasticity));
  const [rounding, setRounding] = useState(initial.rounding);
  const [strategy, setStrategy] = useState(initial.strategy);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  async function handleGenerate() {
    setBusy(true);
    setError(null);
    setNote(null);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      const result = await generatePricing(session.access_token, hotelId, horizon, {
        min_rate: Number(minRate),
        max_rate: Number(maxRate),
        max_change_pct: Number(maxChange),
        elasticity: Number(elasticity),
        rounding,
        strategy,
      });
      setNote(`Recommendation run ${result.run?.version ?? ""} generated.`);
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error
          ? caught.message
          : "The pricing recommendation could not be generated.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-lg border border-line bg-surface">
      <div className="flex flex-col gap-2 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-ink">Constraints and scenario</h2>
          <p className="mt-1 text-xs text-muted">
            Elasticity is a simulation assumption. Existing reservations are never repriced.
          </p>
        </div>
        <span className="rounded border border-line bg-canvas px-2.5 py-1 text-xs font-medium text-muted">
          {horizon}-day horizon
        </span>
      </div>
      <div className="grid gap-4 px-5 py-5 sm:grid-cols-2 lg:grid-cols-3">
        <div>
          <label className="text-xs font-medium text-muted" htmlFor="pricing-min-rate">
            Minimum rate
          </label>
          <input
            className={inputClass}
            id="pricing-min-rate"
            min="0.01"
            onChange={(event) => setMinRate(event.target.value)}
            step="0.01"
            type="number"
            value={minRate}
          />
        </div>
        <div>
          <label className="text-xs font-medium text-muted" htmlFor="pricing-max-rate">
            Maximum rate
          </label>
          <input
            className={inputClass}
            id="pricing-max-rate"
            min="0.01"
            onChange={(event) => setMaxRate(event.target.value)}
            step="0.01"
            type="number"
            value={maxRate}
          />
        </div>
        <div>
          <label className="text-xs font-medium text-muted" htmlFor="pricing-max-change">
            Maximum daily change (%)
          </label>
          <input
            className={inputClass}
            id="pricing-max-change"
            max="100"
            min="0"
            onChange={(event) => setMaxChange(event.target.value)}
            step="0.5"
            type="number"
            value={maxChange}
          />
        </div>
        <div>
          <label className="text-xs font-medium text-muted" htmlFor="pricing-elasticity">
            Elasticity assumption
          </label>
          <input
            className={inputClass}
            id="pricing-elasticity"
            max="10"
            min="0"
            onChange={(event) => setElasticity(event.target.value)}
            step="0.05"
            type="number"
            value={elasticity}
          />
        </div>
        <div>
          <label className="text-xs font-medium text-muted" htmlFor="pricing-rounding">
            Rate rounding
          </label>
          <select
            className={inputClass}
            id="pricing-rounding"
            onChange={(event) =>
              setRounding(event.target.value as PricingConstraints["rounding"])
            }
            value={rounding}
          >
            {[
              ["none", "No rounding"],
              ["0.5", "0.50"],
              ["1", "1"],
              ["5", "5"],
              ["10", "10"],
            ].map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs font-medium text-muted" htmlFor="pricing-strategy">
            Strategy
          </label>
          <select
            className={inputClass}
            id="pricing-strategy"
            onChange={(event) =>
              setStrategy(event.target.value as PricingConstraints["strategy"])
            }
            value={strategy}
          >
            <option value="conservative">Conservative · lower demand</option>
            <option value="balanced">Balanced · forecast demand</option>
            <option value="aggressive">Aggressive · upper demand</option>
          </select>
        </div>
      </div>
      <div className="flex flex-col gap-3 border-t border-line bg-canvas px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-muted">
          {canManage
            ? "Only an organization owner or admin can generate plans."
            : "Read-only: only an organization owner or admin can generate plans."}
        </p>
        <div className="flex flex-col gap-2 sm:items-end">
          <button
            className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
            disabled={busy || !canManage}
            onClick={handleGenerate}
            type="button"
          >
            {busy
              ? "Generating…"
              : hasRun
                ? "Regenerate recommendation"
                : "Generate recommendation"}
          </button>
          {error ? (
            <p className="max-w-sm text-xs text-red-700" role="alert">
              {error}
            </p>
          ) : null}
          {note ? (
            <p className="max-w-sm text-xs text-primary" role="status">
              {note}
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}
