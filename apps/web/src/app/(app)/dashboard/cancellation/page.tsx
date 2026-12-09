import Link from "next/link";
import { redirect } from "next/navigation";

import { DataProvenance } from "@/components/app/data-provenance";
import { ModelTrainButton } from "@/components/app/model-train-button";
import { ArrowIcon, CancellationIcon } from "@/components/icons";
import {
  ApiError,
  fetchCancellationRisk,
  listHotels,
  type CancellationResponse,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";
import {
  formatDate,
  formatDateTime,
  formatMoneyExact,
  formatNumber,
  formatPercent,
} from "@/lib/format";

export const metadata = { title: "Cancellation risk" };
export const instant = false;

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";
const RISKS = ["high", "medium", "low"] as const;
const PAGE_SIZE = 20;

type SearchParams = { hotel?: string; risk?: string; page?: string };

export default async function CancellationPage({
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
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Cancellation risk</h1>
        <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
          <p className="text-sm font-semibold text-ink">No hotel to score</p>
          <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
            Create a hotel and import resolved bookings before training a cancellation model.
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
  const risk = RISKS.includes(query.risk as (typeof RISKS)[number])
    ? (query.risk as "high" | "medium" | "low")
    : undefined;
  const requestedPage = Number.parseInt(query.page ?? "1", 10);
  const currentPage = Number.isFinite(requestedPage) ? Math.max(1, requestedPage) : 1;
  const offset = (currentPage - 1) * PAGE_SIZE;

  let data: CancellationResponse | null = null;
  let loadError: string | null = null;
  try {
    data = await fetchCancellationRisk(accessToken, selectedHotel.id, risk, PAGE_SIZE, offset);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/login");
    }
    loadError = error instanceof Error ? error.message : "Risk data could not be loaded.";
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Revenue intelligence
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">
            Cancellation risk
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Cancellation probability for eligible future confirmed bookings, using only
            information available at booking time.
          </p>
        </div>
        <ModelTrainButton
          canTrain={selectedHotel.can_manage}
          hasModel={Boolean(data?.model)}
          hotelId={selectedHotel.id}
          kind="cancellation"
        />
      </div>

      <section className="rounded-lg border border-line bg-surface px-5 py-4">
        <form action="/dashboard/cancellation" className="flex flex-wrap items-end gap-3" method="get">
          <div className="min-w-56">
            <label className="text-xs font-medium text-muted" htmlFor="risk-hotel">
              Hotel
            </label>
            <select className={inputClass} defaultValue={selectedHotel.id} id="risk-hotel" name="hotel">
              {hotels.map((hotel) => (
                <option key={hotel.id} value={hotel.id}>
                  {hotel.name} · {hotel.currency}
                </option>
              ))}
            </select>
          </div>
          <button
            className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-canvas"
            type="submit"
          >
            <CancellationIcon className="h-3.5 w-3.5" />
            Apply hotel
          </button>
        </form>
      </section>

      {data?.model ? <DataProvenance labels={data.model.data_labels} /> : null}

      {loadError ? (
        <section className="rounded-lg border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
          {loadError}
        </section>
      ) : data ? (
        data.model ? (
          <RiskContent data={data} risk={risk} />
        ) : (
          <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
            <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
              <CancellationIcon className="h-5 w-5" />
            </span>
            <p className="mt-4 text-sm font-semibold text-ink">No trained risk model</p>
            <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
              Training needs at least 200 resolved bookings with both cancellations and
              completed stays. Owners and admins can train from this page.
            </p>
            <div className="mt-5 flex justify-center">
              <ModelTrainButton
                canTrain={selectedHotel.can_manage}
                hasModel={false}
                hotelId={selectedHotel.id}
                kind="cancellation"
              />
            </div>
          </section>
        )
      ) : null}
    </div>
  );
}

function RiskContent({
  data,
  risk,
}: {
  data: CancellationResponse;
  risk?: "high" | "medium" | "low";
}) {
  const model = data.model;
  if (!model) {
    return null;
  }
  const distribution = [
    { key: "high", label: "High", count: data.distribution.high, color: "bg-red-500" },
    { key: "medium", label: "Medium", count: data.distribution.medium, color: "bg-amber-500" },
    { key: "low", label: "Low", count: data.distribution.low, color: "bg-primary" },
  ];
  const total = Math.max(1, data.distribution.total);
  const totalPages = Math.max(1, Math.ceil(data.total_matching / (data.limit || PAGE_SIZE)));
  const currentPage = Math.floor(data.offset / (data.limit || PAGE_SIZE)) + 1;
  const selectedTest = model.metrics.test[model.metrics.selected_model];
  const baseRateBrier = model.metrics.positive_rate * (1 - model.metrics.positive_rate);
  const weakDiscrimination =
    selectedTest?.roc_auc !== null &&
    selectedTest?.roc_auc !== undefined &&
    selectedTest.roc_auc < 0.65;
  const weakCalibration =
    typeof selectedTest?.brier === "number" &&
    baseRateBrier > 0 &&
    selectedTest.brier >= baseRateBrier;

  function pageHref(target: number) {
    const params = new URLSearchParams({
      hotel: data.hotel.id,
      page: String(target),
    });
    if (risk) {
      params.set("risk", risk);
    }
    return `/dashboard/cancellation?${params}`;
  }

  return (
    <>
      {model.is_stale ? (
        <section className="rounded-lg border border-amber-200 bg-warning-soft px-4 py-3 text-xs text-warning">
          <span className="font-semibold">Stale model.</span>{" "}
          {model.stale_reason ?? "Retrain before relying on these risk scores."}
        </section>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[1fr_0.7fr]">
        <section className="rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-ink">Risk distribution</h2>
            <p className="mt-1 text-xs text-muted">
              {formatNumber(data.distribution.total)} eligible future bookings · average
              probability {formatPercent(data.distribution.average_probability)}
            </p>
          </div>
          <div className="space-y-3 px-5 py-5">
            {distribution.map((item) => (
              <Link
                className="block"
                href={`/dashboard/cancellation?hotel=${data.hotel.id}&risk=${item.key}`}
                key={item.key}
              >
                <span className="flex items-center justify-between text-xs">
                  <span className="font-medium text-ink">{item.label}</span>
                  <span className="tabular text-muted">
                    {formatNumber(item.count)} · {formatPercent(item.count / total)}
                  </span>
                </span>
                <span className="mt-1.5 flex h-2 w-full overflow-hidden rounded-full bg-line">
                  <span
                    className={`block h-full rounded-full ${item.color}`}
                    style={{ width: `${(item.count / total) * 100}%` }}
                  />
                </span>
              </Link>
            ))}
          </div>
          <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
            High ≥ {formatPercent(data.risk_bands.high ?? 0)} · medium ≥{" "}
            {formatPercent(data.risk_bands.medium ?? 0)}. Bands are relative to the observed
            cancellation base rate and eligible scores.
          </div>
        </section>

        <section className="overflow-hidden rounded-lg border border-line bg-surface">
          <div className="grid grid-cols-2 gap-px bg-line">
            {[
              ["Model", model.model_name === "lightgbm" ? "LightGBM" : "Logistic"],
              ["Version", `v${model.version}`],
              ["Cutoff", formatDate(model.training_cutoff)],
              ["Trained", formatDateTime(model.trained_at)],
            ].map(([label, value]) => (
              <div className="bg-surface px-5 py-4" key={label}>
                <p className="text-xs text-muted">{label}</p>
                <p className="tabular mt-1.5 text-sm font-semibold text-ink">{value}</p>
              </div>
            ))}
          </div>
          <div className="border-t border-line px-5 py-3 text-xs text-muted">
            Threshold {formatPercent(model.metrics.threshold)} · base rate{" "}
            {formatPercent(model.metrics.positive_rate)}
          </div>
        </section>
      </div>

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="flex flex-col gap-2 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-ink">Bookings by risk</h2>
            <p className="mt-1 text-xs text-muted">Highest predicted cancellation probability first.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <FilterLink active={!risk} href={`/dashboard/cancellation?hotel=${data.hotel.id}`}>
              All
            </FilterLink>
            {RISKS.map((level) => (
              <FilterLink
                active={risk === level}
                href={`/dashboard/cancellation?hotel=${data.hotel.id}&risk=${level}`}
                key={level}
              >
                {level}
              </FilterLink>
            ))}
          </div>
        </div>
        {data.bookings.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-muted">
            No future confirmed bookings match this filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-left text-sm">
              <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Booking</th>
                  <th className="px-5 py-2.5 font-medium">Arrival</th>
                  <th className="px-5 py-2.5 text-right font-medium">Lead</th>
                  <th className="px-5 py-2.5 text-right font-medium">Rooms</th>
                  <th className="px-5 py-2.5 text-right font-medium">ADR</th>
                  <th className="px-5 py-2.5 font-medium">Segment / channel</th>
                  <th className="px-5 py-2.5 text-right font-medium">Risk</th>
                  <th className="px-5 py-2.5 font-medium">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.bookings.map((booking) => (
                  <tr key={booking.booking_id}>
                    <td className="px-5 py-3 font-medium text-ink">{booking.booking_id}</td>
                    <td className="px-5 py-3 text-muted">{formatDate(booking.arrival_date)}</td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(booking.lead_time_days)}d
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatNumber(booking.room_quantity)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatMoneyExact(booking.adr, data.hotel.currency)}
                    </td>
                    <td className="px-5 py-3 text-muted">
                      {booking.market_segment} · {booking.channel}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <span
                        className={`tabular inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${
                          booking.risk_level === "high"
                            ? "border-red-200 bg-red-50 text-red-700"
                            : booking.risk_level === "medium"
                              ? "border-amber-200 bg-warning-soft text-warning"
                              : "border-primary/20 bg-primary-soft text-primary"
                        }`}
                      >
                        {formatPercent(booking.probability)} {booking.risk_level}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-xs text-muted">
                      {booking.factors
                        .slice(0, 2)
                        .map((factor) => `${factor.feature} ${factor.direction}`)
                        .join("; ") || "No strong factor"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex flex-col gap-2 border-t border-line bg-canvas px-5 py-3 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            {data.scoring_scope} Scored {formatNumber(data.scored_total)} of at most{" "}
            {formatNumber(data.scoring_limit)} bookings at training time.
          </span>
          {data.total_matching > 0 ? (
            <span>
              Showing {formatNumber(data.offset + 1)}–
              {formatNumber(
                Math.min(data.offset + data.bookings.length, data.total_matching),
              )}{" "}
              of {formatNumber(data.total_matching)} matching
            </span>
          ) : null}
        </div>
        {totalPages > 1 ? (
          <div className="flex items-center justify-between gap-3 border-t border-line bg-canvas px-5 py-3 text-xs">
            <Link
              className={`inline-flex items-center gap-1.5 font-medium ${
                currentPage <= 1
                  ? "pointer-events-none text-muted/50"
                  : "text-primary hover:underline"
              }`}
              href={pageHref(currentPage - 1)}
            >
              <ArrowIcon className="h-3.5 w-3.5 rotate-180" />
              Previous
            </Link>
            <span className="text-muted">
              Page {formatNumber(currentPage)} of {formatNumber(totalPages)}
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

      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Chronological evaluation</h2>
          <p className="mt-1 text-xs text-muted">
            Validation and held-out test metrics at the validation-selected threshold. Model
            selection uses validation PR-AUC only; test metrics are reported for transparency.
          </p>
          {weakDiscrimination ? (
            <p className="mt-3 rounded border border-amber-200 bg-warning-soft px-3 py-2 text-xs text-warning">
              Weak discrimination: test ROC-AUC is {formatNumber(selectedTest?.roc_auc ?? 0, 2)}.
              Treat these probabilities as relative risk indicators, not precise cancellation
              likelihoods.
            </p>
          ) : null}
          {weakCalibration ? (
            <p className="mt-2 rounded border border-amber-200 bg-warning-soft px-3 py-2 text-xs text-warning">
              Weak calibration: test Brier score does not beat the base-rate reference{" "}
              {formatNumber(baseRateBrier, 3)}. Probabilities may be systematically over- or
              under-stated.
            </p>
          ) : null}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-left text-sm">
            <thead className="bg-canvas text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-5 py-2.5 font-medium">Split</th>
                <th className="px-5 py-2.5 font-medium">Model</th>
                <th className="px-5 py-2.5 text-right font-medium">Precision</th>
                <th className="px-5 py-2.5 text-right font-medium">Recall</th>
                <th className="px-5 py-2.5 text-right font-medium">F1</th>
                <th className="px-5 py-2.5 text-right font-medium">ROC-AUC</th>
                <th className="px-5 py-2.5 text-right font-medium">PR-AUC</th>
                <th className="px-5 py-2.5 text-right font-medium">Brier</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(["validation", "test"] as const).flatMap((split) =>
                Object.entries(model.metrics[split]).map(([name, metrics]) => (
                  <tr key={`${split}-${name}`}>
                    <td className="px-5 py-3 capitalize text-muted">{split}</td>
                    <td className="px-5 py-3 font-medium text-ink">
                      {name === "lightgbm" ? "LightGBM" : "Logistic"}
                      {model.metrics.selected_model === name ? (
                        <span className="ml-2 rounded border border-primary/20 bg-primary-soft px-1.5 py-0.5 text-[10px] text-primary">
                          selected
                        </span>
                      ) : null}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatPercent(metrics.precision)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatPercent(metrics.recall)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {formatPercent(metrics.f1)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {metrics.roc_auc === null ? "—" : formatNumber(metrics.roc_auc, 3)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-muted">
                      {metrics.pr_auc === null ? "—" : formatNumber(metrics.pr_auc, 3)}
                    </td>
                    <td className="tabular px-5 py-3 text-right text-ink">
                      {formatNumber(metrics.brier, 3)}
                    </td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-line bg-canvas px-5 py-3 text-xs text-muted">
          {model.metrics.evaluation_version
            ? `Evaluation method: ${model.metrics.evaluation_version}. Test metrics never selected the model.`
            : "Legacy run: the evaluation method version was not stored. Retrain to record validation-only selection."}
        </div>
      </section>

      <section className="rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-sm font-semibold text-ink">Method and limitations</h2>
        </div>
        <ul className="grid gap-2 px-5 py-4 text-xs leading-5 text-muted sm:grid-cols-2">
          {data.assumptions.map((item) => (
            <li className="flex gap-2" key={item}>
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-line-strong" />
              {item}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function FilterLink({
  href,
  active,
  children,
}: {
  href: string;
  active: boolean;
  children: React.ReactNode;
}) {
  return (
    <Link
      className={`rounded border px-2.5 py-1 text-xs font-medium capitalize transition ${
        active
          ? "border-primary/30 bg-primary-soft text-primary"
          : "border-line bg-surface text-muted hover:border-line-strong hover:text-ink"
      }`}
      href={href}
    >
      {children}
    </Link>
  );
}
