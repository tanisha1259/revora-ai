import Link from "next/link";
import { redirect } from "next/navigation";

import { DemandForecastChart } from "@/components/app/charts";
import { DataProvenance } from "@/components/app/data-provenance";
import { ModelTrainButton } from "@/components/app/model-train-button";
import { ArrowIcon, ForecastIcon } from "@/components/icons";
import {
  ApiError,
  fetchForecast,
  listHotels,
  type ForecastMetrics,
  type ForecastResponse,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatNumber, formatPercent } from "@/lib/format";

export const metadata = { title: "Forecasting" };
export const instant = false;

const HORIZONS = [7, 14, 30, 90] as const;
const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

type SearchParams = { hotel?: string; horizon?: string };

export default async function ForecastingPage({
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
      <EmptyShell
        body="Create an active hotel and import at least 180 days of realized bookings before training a demand model."
        title="No hotel to forecast"
      />
    );
  }

  const selectedHotel = hotels.find((hotel) => hotel.id === query.hotel) ?? hotels[0];
  const requested = Number.parseInt(query.horizon ?? "30", 10);
  const horizon = HORIZONS.includes(requested as (typeof HORIZONS)[number])
    ? requested
    : 30;

  let forecast: ForecastResponse | null = null;
  let loadError: string | null = null;
  try {
    forecast = await fetchForecast(accessToken, selectedHotel.id, horizon);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/login");
    }
    loadError = error instanceof Error ? error.message : "Forecast could not be loaded.";
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Revenue intelligence
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Forecasting</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Daily room-night demand from a leakage-safe LightGBM model, compared with a
            seasonal naive baseline. Selection uses validation WAPE only, and a bounded
            recursive backtest checks multi-step behaviour when history allows.
          </p>
        </div>
        <ModelTrainButton
          canTrain={selectedHotel.can_manage}
          hasModel={Boolean(forecast?.model)}
          hotelId={selectedHotel.id}
          kind="forecast"
        />
      </div>

      <section className="rounded-lg border border-line bg-surface px-5 py-4">
        <form action="/dashboard/forecasting" className="flex flex-wrap items-end gap-3" method="get">
          <div className="min-w-56">
            <label className="text-xs font-medium text-muted" htmlFor="forecast-hotel">
              Hotel
            </label>
            <select className={inputClass} defaultValue={selectedHotel.id} id="forecast-hotel" name="hotel">
              {hotels.map((hotel) => (
                <option key={hotel.id} value={hotel.id}>
                  {hotel.name} · {hotel.currency}
                </option>
              ))}
            </select>
          </div>
          <input name="horizon" type="hidden" value={horizon} />
          <button
            className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-canvas"
            type="submit"
          >
            <ForecastIcon className="h-3.5 w-3.5" />
            Apply hotel
          </button>
        </form>
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <span className="text-xs text-muted">Horizon</span>
          {HORIZONS.map((option) => (
            <Link
              className={`rounded border px-2.5 py-1 text-xs font-medium transition ${
                option === horizon
                  ? "border-primary/30 bg-primary-soft text-primary"
                  : "border-line bg-surface text-muted hover:border-line-strong hover:text-ink"
              }`}
              href={`/dashboard/forecasting?hotel=${selectedHotel.id}&horizon=${option}`}
              key={option}
            >
              {option} days
            </Link>
          ))}
        </div>
      </section>

      {forecast?.model ? <DataProvenance labels={forecast.model.data_labels} /> : null}

      {loadError ? (
        <section className="rounded-lg border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
          {loadError}
        </section>
      ) : forecast ? (
        forecast.model ? (
          <ForecastContent forecast={forecast} horizon={horizon} />
        ) : (
          <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
            <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
              <ForecastIcon className="h-5 w-5" />
            </span>
            <p className="mt-4 text-sm font-semibold text-ink">No trained demand model</p>
            <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
              Training needs at least 180 days of realized room nights. Owners and admins
              can train from this page; no metrics or predictions are shown until a model
              exists.
            </p>
            <div className="mt-5 flex justify-center">
              <ModelTrainButton
                canTrain={selectedHotel.can_manage}
                hasModel={false}
                hotelId={selectedHotel.id}
                kind="forecast"
              />
            </div>
          </section>
        )
      ) : null}
    </div>
  );
}

function ForecastContent({
  forecast,
  horizon,
}: {
  forecast: ForecastResponse;
  horizon: number;
}) {
  const model = forecast.model;
  if (!model) {
    return null;
  }
  const totalPredicted = forecast.forecast.reduce(
    (sum, point) => sum + point.predicted_room_nights,
    0,
  );
  const averageOccupancy =
    forecast.forecast.length > 0
      ? forecast.forecast.reduce((sum, point) => sum + point.predicted_occupancy, 0) /
        forecast.forecast.length
      : 0;
  const limitedDays = forecast.forecast.filter((point) => point.capacity_limited).length;

  return (
    <>
      {model.is_stale ? (
        <section className="rounded-lg border border-amber-200 bg-warning-soft px-4 py-3 text-xs text-warning">
          <span className="font-semibold">Stale model.</span>{" "}
          {model.stale_reason ?? "Retrain before relying on these forecasts."}
        </section>
      ) : null}

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4">
          {[
            ["Model", model.model_name === "lightgbm" ? "LightGBM" : "Seasonal naive"],
            ["Version", `v${model.version}`],
            ["Training cutoff", formatDate(model.training_cutoff)],
            ["Trained", formatDateTime(model.trained_at)],
          ].map(([label, value]) => (
            <div className="bg-surface px-5 py-4" key={label}>
              <p className="text-xs text-muted">{label}</p>
              <p className="tabular mt-1.5 text-sm font-semibold text-ink">{value}</p>
            </div>
          ))}
        </div>
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            {horizon}-day forecast · {formatNumber(model.horizon_days)} days stored
          </span>
          <span>{model.metrics.selected_reason}</span>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[1.4fr_0.6fr]">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Realized and predicted demand</h2>
            <p className="mt-1 text-xs text-muted">
              Room nights per stay date. The shaded band is derived from validation residuals.
            </p>
          </div>
          <div className="px-5 py-5">
            <DemandForecastChart
              capacity={forecast.hotel.room_capacity}
              forecast={forecast.forecast}
              history={forecast.history}
            />
          </div>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Horizon summary</h2>
          </div>
          <dl className="divide-y divide-line text-sm">
            {[
              ["Predicted room nights", formatNumber(totalPredicted)],
              ["Average occupancy", formatPercent(averageOccupancy)],
              ["Capacity-limited days", formatNumber(limitedDays)],
              [
                "Uncertainty half-width",
                `${formatNumber(model.metrics.uncertainty_half_width, 1)} room nights`,
              ],
              ["Rooms", formatNumber(forecast.hotel.room_capacity)],
            ].map(([label, value]) => (
              <div className="flex items-center justify-between gap-3 px-5 py-3" key={label}>
                <dt className="text-xs text-muted">{label}</dt>
                <dd className="tabular text-sm font-semibold text-ink">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
            Occupancy can exceed 100% when unconstrained demand exceeds capacity; those days
            are flagged rather than clamped.
          </div>
        </section>
      </div>

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Chronological evaluation</h2>
          <p className="mt-1 text-xs text-muted">
            One-step-ahead errors on the validation and held-out test windows. WAPE is lower
            when better.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left text-sm">
            <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-5 py-2.5 font-medium">Split</th>
                <th className="px-5 py-2.5 font-medium">Model</th>
                <th className="px-5 py-2.5 text-right font-medium">MAE</th>
                <th className="px-5 py-2.5 text-right font-medium">RMSE</th>
                <th className="px-5 py-2.5 text-right font-medium">WAPE</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(["validation", "test"] as const).flatMap((split) =>
                Object.entries(model.metrics[split]).map(([name, metrics]) => (
                  <tr key={`${split}-${name}`}>
                    <td className="px-5 py-3 capitalize text-muted">{split}</td>
                    <td className="px-5 py-3 font-medium text-ink">
                      {name === "lightgbm" ? "LightGBM" : "Seasonal naive"}
                      {model.metrics.selected_model === name ? (
                        <span className="ml-2 rounded border border-primary/20 bg-primary-soft px-1.5 py-0.5 text-[10px] text-primary">
                          selected
                        </span>
                      ) : null}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(metrics.mae, 2)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(metrics.rmse, 2)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatPercent(metrics.wape)}
                    </td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
          {model.metrics.evaluation_version
            ? `Evaluation method: ${model.metrics.evaluation_version}. The test window was reported, not used to select the model.`
            : "Legacy run: the evaluation method version was not stored. Retrain to record validation-only selection."}
        </div>
        <RecursiveBacktest value={model.metrics} />
      </section>

      <Assumptions items={forecast.assumptions} />
    </>
  );
}

function RecursiveBacktest({ value }: { value: ForecastMetrics }) {
  const raw = value.recursive_backtest;
  if (!raw || raw.available !== true) {
    return null;
  }
  const horizon = Number(raw.horizon_days ?? 0);
  const origins = Number(raw.origin_count ?? 0);
  const lightgbm = (raw.lightgbm ?? {}) as Record<string, number>;
  const baseline = (raw.seasonal_naive ?? {}) as Record<string, number>;

  return (
    <div className="border-t border-line px-5 py-4">
      <p className="text-sm font-semibold text-ink">Recursive multi-step check</p>
      <p className="mt-1 text-xs leading-5 text-muted">
        One-step errors above do not show how prediction feedback behaves. This bounded
        rolling-origin check re-forecasts {horizon}-day windows recursively at {origins}{" "}
        earlier origin{origins === 1 ? "" : "s"}.
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="rounded border border-line bg-canvas px-3.5 py-3">
          <p className="text-xs font-semibold text-ink">LightGBM</p>
          <p className="tabular mt-1.5 text-xs text-muted">
            MAE {formatNumber(lightgbm.mae ?? 0, 2)} · RMSE{" "}
            {formatNumber(lightgbm.rmse ?? 0, 2)} · WAPE{" "}
            {formatPercent(lightgbm.wape ?? 0)}
          </p>
        </div>
        <div className="rounded border border-line bg-canvas px-3.5 py-3">
          <p className="text-xs font-semibold text-ink">Seasonal naive</p>
          <p className="tabular mt-1.5 text-xs text-muted">
            MAE {formatNumber(baseline.mae ?? 0, 2)} · RMSE{" "}
            {formatNumber(baseline.rmse ?? 0, 2)} · WAPE{" "}
            {formatPercent(baseline.wape ?? 0)}
          </p>
        </div>
      </div>
    </div>
  );
}

function Assumptions({ items }: { items: string[] }) {
  return (
    <section className="rounded-lg border border-line bg-surface">
      <div className="border-b border-line px-5 py-4">
        <h2 className="text-sm font-semibold text-ink">Method and limitations</h2>
      </div>
      <ul className="grid gap-2 px-5 py-4 text-xs leading-5 text-muted sm:grid-cols-2">
        {items.map((item) => (
          <li className="flex gap-2" key={item}>
            <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-line-strong" />
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}

function EmptyShell({ title, body }: { title: string; body: string }) {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight text-ink">Forecasting</h1>
      <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
        <p className="text-sm font-semibold text-ink">{title}</p>
        <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">{body}</p>
        <Link
          className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
          href="/dashboard/hotels"
        >
          Manage hotels
          <ArrowIcon className="h-3.5 w-3.5" />
        </Link>
      </section>
    </div>
  );
}
