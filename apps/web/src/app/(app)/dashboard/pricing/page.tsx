import Link from "next/link";
import { redirect } from "next/navigation";

import { PricingRateChart } from "@/components/app/charts";
import { DataProvenance } from "@/components/app/data-provenance";
import { PricingControls } from "@/components/app/pricing-controls";
import { ArrowIcon, PricingIcon } from "@/components/icons";
import {
  ApiError,
  fetchPricing,
  listHotels,
  type PricingConstraints,
  type PricingResponse,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  formatMoneyExact,
  formatNumber,
  formatPercent,
} from "@/lib/format";

export const metadata = { title: "Pricing" };
export const instant = false;

const HORIZONS = [7, 14, 30, 90] as const;
const PAGE_SIZE = 10;
const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

const DEFAULT_CONSTRAINTS: PricingConstraints = {
  min_rate: 1,
  max_rate: 100000,
  max_change_pct: 10,
  elasticity: 1,
  rounding: "1",
  strategy: "balanced",
};

type SearchParams = { hotel?: string; horizon?: string; page?: string };

export default async function PricingPage({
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
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Pricing</h1>
        <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
          <p className="text-sm font-semibold text-ink">No hotel to price</p>
          <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
            Create a hotel, import realized history, and train a demand forecast before
            generating constrained pricing recommendations.
          </p>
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

  const selectedHotel = hotels.find((hotel) => hotel.id === query.hotel) ?? hotels[0];
  const requested = Number.parseInt(query.horizon ?? "30", 10);
  const horizon = HORIZONS.includes(requested as (typeof HORIZONS)[number])
    ? requested
    : 30;

  let data: PricingResponse | null = null;
  let loadError: string | null = null;
  try {
    data = await fetchPricing(accessToken, selectedHotel.id, horizon);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/login");
    }
    loadError = error instanceof Error ? error.message : "Pricing could not be loaded.";
  }

  const constraints = data?.config.constraints ?? DEFAULT_CONSTRAINTS;
  const canManage = data?.config.can_manage ?? selectedHotel.can_manage;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Revenue intelligence
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Pricing</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Deterministic, capacity-constrained rate recommendations with explicit elasticity
            assumptions. Existing reservations are never repriced and every number is
            simulated from stored evidence.
          </p>
        </div>
        <Link
          className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-canvas"
          href="/dashboard/forecasting"
        >
          <PricingIcon className="h-3.5 w-3.5" />
          Review forecast
        </Link>
      </div>

      <section className="rounded-lg border border-line bg-surface px-5 py-4">
        <form action="/dashboard/pricing" className="flex flex-wrap items-end gap-3" method="get">
          <div className="min-w-56">
            <label className="text-xs font-medium text-muted" htmlFor="pricing-hotel">
              Hotel
            </label>
            <select
              className={inputClass}
              defaultValue={selectedHotel.id}
              id="pricing-hotel"
              name="hotel"
            >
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
            <PricingIcon className="h-3.5 w-3.5" />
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
              href={`/dashboard/pricing?hotel=${selectedHotel.id}&horizon=${option}`}
              key={option}
            >
              {option} days
            </Link>
          ))}
        </div>
      </section>

      {data?.data_labels.length ? <DataProvenance labels={data.data_labels} /> : null}

      {loadError ? (
        <section className="rounded-lg border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
          {loadError}
        </section>
      ) : data ? (
        <>
          <PricingControls
            canManage={canManage}
            hasRun={Boolean(data.run)}
            hotelId={selectedHotel.id}
            horizon={horizon}
            initial={constraints}
          />
          {data.warnings.length ? <Warnings items={data.warnings} /> : null}
          {data.run && data.summary ? (
            <PricingContent data={data} horizon={horizon} page={query.page} />
          ) : (
            <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
              <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
                <PricingIcon className="h-5 w-5" />
              </span>
              <p className="mt-4 text-sm font-semibold text-ink">
                No recommendation run for this horizon
              </p>
              <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
                Generation needs a trained demand forecast and at least 30 realized room
                nights in the trailing year. Owners and admins can generate a plan above.
              </p>
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}

function PricingContent({
  data,
  horizon,
  page,
}: {
  data: PricingResponse;
  horizon: number;
  page?: string;
}) {
  const summary = data.summary;
  const model = data.model;
  const run = data.run;
  if (!summary || !model || !run) {
    return null;
  }

  const totalPages = Math.max(1, Math.ceil(data.recommendations.length / PAGE_SIZE));
  const requested = Number.parseInt(page ?? "1", 10);
  const currentPage = Number.isFinite(requested)
    ? Math.min(Math.max(1, requested), totalPages)
    : 1;
  const visible = data.recommendations.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );

  const kpis = [
    {
      label: "Baseline revenue",
      value: formatCurrency(summary.baseline_revenue, data.hotel.currency),
      hint: "Reference rate, same assumptions",
    },
    {
      label: "Recommended revenue",
      value: formatCurrency(summary.recommended_revenue, data.hotel.currency),
      hint: "Capacity-constrained simulation",
    },
    {
      label: "Simulated change",
      value: `${formatCurrency(summary.revenue_change, data.hotel.currency)} · ${formatPercent(
        summary.revenue_change_pct,
      )}`,
      hint: "Not a guaranteed uplift",
    },
    {
      label: "Average rate",
      value: formatMoneyExact(summary.average_recommended_rate, data.hotel.currency),
      hint: `Reference ${formatMoneyExact(
        summary.average_reference_rate,
        data.hotel.currency,
      )}`,
    },
  ];

  function pageHref(target: number) {
    return `/dashboard/pricing?hotel=${data.hotel.id}&horizon=${horizon}&page=${target}`;
  }

  return (
    <>
      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4">
          {kpis.map((metric) => (
            <div className="bg-surface px-5 py-5" key={metric.label}>
              <p className="text-xs font-medium text-muted">{metric.label}</p>
              <p className="tabular mt-3 text-xl font-semibold text-ink">{metric.value}</p>
              <p className="mt-1 text-xs text-muted">{metric.hint}</p>
            </div>
          ))}
        </div>
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            {summary.days_priced} days · {summary.held_days} held ·{" "}
            {summary.capacity_limited_days} capacity-limited
          </span>
          <span className="capitalize">
            {summary.strategy} strategy · run v{run.version}
          </span>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[1.4fr_0.6fr]">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Reference versus recommended rate</h2>
            <p className="mt-1 text-xs text-muted">
              Per stay date in {data.hotel.currency}. Reference rates use trailing realized ADR
              by weekday, clamped to the configured bounds.
            </p>
          </div>
          <div className="px-5 py-5">
            <PricingRateChart data={data.recommendations} currency={data.hotel.currency} />
          </div>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Model provenance</h2>
          </div>
          <dl className="divide-y divide-line text-sm">
            {[
              [
                "Forecast",
                `${model.forecast_model_name === "lightgbm" ? "LightGBM" : "Seasonal naive"} · v${model.forecast_version}`,
              ],
              ["Forecast cutoff", formatDate(model.forecast_training_cutoff)],
              [
                "Cancellation risk",
                model.cancellation_reliable
                  ? `Applied · ROC-AUC ${formatNumber(model.cancellation_roc_auc ?? 0, 2)}`
                  : "Disabled",
              ],
              ["Run generated", formatDateTime(run.created_at)],
            ].map(([label, value]) => (
              <div className="flex items-center justify-between gap-3 px-5 py-3" key={label}>
                <dt className="text-xs text-muted">{label}</dt>
                <dd className="tabular text-right text-sm font-semibold text-ink">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
            {model.forecast_is_stale ? (
              <span className="text-warning">
                Forecast is stale. {model.forecast_stale_reason}
              </span>
            ) : (
              model.cancellation_reliability_reason ??
              "Cancellation risk is applied only when it passes the reliability gate."
            )}
          </div>
        </section>
      </div>

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="flex flex-col gap-2 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-ink">Daily recommendations</h2>
            <p className="mt-1 text-xs text-muted">
              Existing rooms are separated from incremental demand. Revenue is simulated, not
              realized.
            </p>
          </div>
          <span className="text-xs text-muted">
            {formatNumber(data.recommendations.length)} days · page {currentPage} of{" "}
            {totalPages}
          </span>
        </div>
        {visible.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-muted">
            No recommendations are available for this page.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1080px] text-left text-sm">
              <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Date</th>
                  <th className="px-5 py-2.5 text-right font-medium">Reference</th>
                  <th className="px-5 py-2.5 text-right font-medium">Recommended</th>
                  <th className="px-5 py-2.5 text-right font-medium">Change</th>
                  <th className="px-5 py-2.5 text-right font-medium">Occupancy</th>
                  <th className="px-5 py-2.5 text-right font-medium">Incremental rooms</th>
                  <th className="px-5 py-2.5 text-right font-medium">Simulated revenue</th>
                  <th className="px-5 py-2.5 font-medium">Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {visible.map((item) => (
                  <tr key={item.date}>
                    <td className="px-5 py-3 font-medium text-ink">{formatDate(item.date)}</td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatMoneyExact(item.reference_rate, data.hotel.currency)}
                    </td>
                    <td className="tabular px-5 py-3 text-right font-semibold text-ink">
                      {formatMoneyExact(item.recommended_rate, data.hotel.currency)}
                    </td>
                    <td
                      className={`tabular px-5 py-3 text-right ${
                        item.change_pct > 0
                          ? "text-primary"
                          : item.change_pct < 0
                            ? "text-warning"
                            : "text-muted"
                      }`}
                    >
                      {formatPercent(item.change_pct)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatPercent(item.expected_occupancy)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(item.expected_incremental_rooms, 1)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatCurrency(item.recommended_revenue, data.hotel.currency)}
                      {item.capacity_limited ? (
                        <span className="ml-2 rounded border border-amber-200 bg-warning-soft px-1.5 py-0.5 text-[10px] text-warning">
                          capped
                        </span>
                      ) : null}
                    </td>
                    <td className="max-w-md px-5 py-3 text-xs leading-5 text-muted">
                      {item.explanation}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {totalPages > 1 ? (
          <div className="flex items-center justify-between gap-3 border-t border-line bg-canvas px-5 py-3 text-xs">
            <Link
              className={`inline-flex items-center gap-1.5 font-medium ${
                currentPage <= 1 ? "pointer-events-none text-muted/50" : "text-primary hover:underline"
              }`}
              href={pageHref(currentPage - 1)}
            >
              <ArrowIcon className="h-3.5 w-3.5 rotate-180" />
              Previous
            </Link>
            <span className="text-muted">
              Showing {formatNumber((currentPage - 1) * PAGE_SIZE + 1)}–
              {formatNumber(Math.min(currentPage * PAGE_SIZE, data.recommendations.length))} of{" "}
              {formatNumber(data.recommendations.length)}
            </span>
            <Link
              className={`inline-flex items-center gap-1.5 font-medium ${
                currentPage >= totalPages
                  ? "pointer-events-none text-muted/50"
                  : "text-primary hover:underline"
              }`}
              href={pageHref(currentPage + 1)}
            >
              Next
              <ArrowIcon className="h-3.5 w-3.5" />
            </Link>
          </div>
        ) : null}
      </section>

      {data.scenarios.length ? (
        <section className="overflow-hidden rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">
              Strategy comparison · common demand scenario
            </h2>
            <p className="mt-1 text-xs text-muted">
              Every strategy is re-evaluated on the same forecast-centre demand base, so the
              differences reflect rate caps and thresholds rather than different demand
              assumptions. The native basis each strategy would use is shown alongside.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Strategy</th>
                  <th className="px-5 py-2.5 font-medium">Demand basis</th>
                  <th className="px-5 py-2.5 text-right font-medium">Average rate</th>
                  <th className="px-5 py-2.5 text-right font-medium">Baseline</th>
                  <th className="px-5 py-2.5 text-right font-medium">Recommended</th>
                  <th className="px-5 py-2.5 text-right font-medium">Change</th>
                  <th className="px-5 py-2.5 text-right font-medium">Native view</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.scenarios.map((row) => (
                  <tr key={row.strategy}>
                    <td className="px-5 py-3 font-medium capitalize text-ink">{row.strategy}</td>
                    <td className="px-5 py-3 text-xs text-muted">
                      Native {demandBasisLabel(row.native_demand_basis)} · common{" "}
                      {demandBasisLabel(row.common_demand_basis)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatMoneyExact(row.average_recommended_rate, data.hotel.currency)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatCurrency(row.baseline_revenue, data.hotel.currency)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatCurrency(row.recommended_revenue, data.hotel.currency)}
                    </td>
                    <td
                      className={`tabular px-5 py-3 text-right ${
                        row.revenue_change >= 0 ? "text-primary" : "text-warning"
                      }`}
                    >
                      {formatPercent(row.revenue_change_pct)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-xs text-muted">
                      {formatPercent(row.native_revenue_change_pct)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
            {data.scenarios[0]?.held_days ?? 0} day(s) held at the reference rate. This comparison
            is an explicit simulation assumption, not a guaranteed uplift.
          </div>
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="overflow-hidden rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Elasticity sensitivity</h2>
            <p className="mt-1 text-xs text-muted">
              Holds the recommended rates fixed and varies the elasticity assumption.
            </p>
          </div>
          <table className="w-full text-left text-sm">
            <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-5 py-2.5 font-medium">Elasticity</th>
                <th className="px-5 py-2.5 text-right font-medium">Baseline</th>
                <th className="px-5 py-2.5 text-right font-medium">Recommended</th>
                <th className="px-5 py-2.5 text-right font-medium">Change</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.sensitivity.map((row) => (
                <tr key={row.elasticity}>
                  <td className="tabular px-5 py-3 text-ink">{formatNumber(row.elasticity, 2)}</td>
                  <td className="tabular px-5 py-3 text-right text-muted">
                    {formatCurrency(row.baseline_revenue, data.hotel.currency)}
                  </td>
                  <td className="tabular px-5 py-3 text-right text-ink">
                    {formatCurrency(row.recommended_revenue, data.hotel.currency)}
                  </td>
                  <td
                    className={`tabular px-5 py-3 text-right ${
                      row.revenue_change >= 0 ? "text-primary" : "text-warning"
                    }`}
                  >
                    {formatCurrency(row.revenue_change, data.hotel.currency)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Method and limitations</h2>
          </div>
          <ul className="grid gap-2 px-5 py-4 text-xs leading-5 text-muted">
            {data.assumptions.map((item) => (
              <li className="flex gap-2" key={item}>
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-line-strong" />
                {item}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}

function demandBasisLabel(basis: string): string {
  switch (basis) {
    case "lower_bound":
      return "lower bound";
    case "upper_bound":
      return "upper bound";
    case "forecast_room_nights":
      return "forecast centre";
    default:
      return basis.replace(/_/g, " ");
  }
}

function Warnings({ items }: { items: string[] }) {
  return (
    <section className="rounded-lg border border-amber-200 bg-warning-soft px-4 py-3 text-xs text-warning">
      <p className="font-semibold">Simulation warnings</p>
      <ul className="mt-2 space-y-1.5">
        {items.map((item) => (
          <li className="flex gap-2" key={item}>
            <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400" />
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}
