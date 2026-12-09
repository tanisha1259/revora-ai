import type {
  ForecastHistoryPoint,
  ForecastPoint,
  MonthlyPoint,
  PricingRecommendation,
  TrendPoint,
} from "@/lib/api";
import {
  formatCompactCurrency,
  formatMonth,
  formatNumber,
  formatPercent,
  formatShortDate,
} from "@/lib/format";

const WIDTH = 760;
const HEIGHT = 270;
const PADDING = { top: 20, right: 20, bottom: 46, left: 60 };
const AXIS_TEXT = "#475569";
const GRID = "#e2e8f0";

function scale(value: number, max: number, height: number) {
  return height - (value / max) * height;
}

function linePath(
  values: number[],
  max: number,
  plotWidth: number,
  plotHeight: number,
) {
  const step = values.length > 1 ? plotWidth / (values.length - 1) : 0;
  return values
    .map((value, index) => {
      const x = index * step;
      const y = scale(value, max, plotHeight);
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

function labelIndexes(length: number, maximum = 5) {
  if (length <= maximum) {
    return Array.from({ length }, (_, index) => index);
  }
  return Array.from({ length: maximum }, (_, index) =>
    Math.round((index * (length - 1)) / (maximum - 1)),
  );
}

function anchor(index: number, length: number) {
  if (index === 0) {
    return "start" as const;
  }
  if (index === length - 1) {
    return "end" as const;
  }
  return "middle" as const;
}

export function OccupancyChart({ data }: { data: TrendPoint[] }) {
  const plotWidth = WIDTH - PADDING.left - PADDING.right;
  const plotHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const realized = data.map((point) => point.realized_occupancy);
  const booked = data.map((point) => point.booked_occupancy);
  const peak = Math.max(0, ...realized, ...booked);
  const domain = Math.max(0.25, Math.ceil(peak * 4) / 4);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((tick) => tick * domain);
  const dateLabels = labelIndexes(data.length);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded bg-primary" />
          Realized occupancy
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded border-t border-dashed border-slate-400" />
          Booked occupancy
        </span>
      </div>
      <svg
        aria-label="Daily occupancy trend: realized and booked"
        className="h-auto w-full"
        role="img"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      >
        <title>Daily occupancy trend</title>
        <g transform={`translate(${PADDING.left} ${PADDING.top})`}>
          {ticks.map((tick) => {
            const y = scale(tick, domain, plotHeight);
            return (
              <g key={tick}>
                <line
                  stroke={GRID}
                  strokeWidth="1"
                  x1="0"
                  x2={plotWidth}
                  y1={y}
                  y2={y}
                />
                <text
                  fill={AXIS_TEXT}
                  fontSize="11"
                  fontWeight="500"
                  textAnchor="end"
                  x="-10"
                  y={y + 4}
                >
                  {formatPercent(tick, 0)}
                </text>
              </g>
            );
          })}
          <line
            stroke="#cbd5e1"
            strokeWidth="1"
            x1="0"
            x2={plotWidth}
            y1={plotHeight}
            y2={plotHeight}
          />
          <path
            d={linePath(booked, domain, plotWidth, plotHeight)}
            fill="none"
            stroke="#94a3b8"
            strokeDasharray="4 4"
            strokeWidth="1.5"
          />
          <path
            d={linePath(realized, domain, plotWidth, plotHeight)}
            fill="none"
            stroke="#146b60"
            strokeWidth="2"
          />
          {dateLabels.map((index) => {
            if (!data[index]) {
              return null;
            }
            const x =
              data.length > 1 ? (index * plotWidth) / (data.length - 1) : plotWidth / 2;
            return (
              <text
                fill={AXIS_TEXT}
                fontSize="11"
                fontWeight="500"
                key={data[index].date}
                textAnchor={anchor(index, data.length)}
                x={x}
                y={plotHeight + 24}
              >
                {formatShortDate(data[index].date)}
              </text>
            );
          })}
        </g>
      </svg>
    </div>
  );
}

export function RevenueChart({
  data,
  currency,
}: {
  data: MonthlyPoint[];
  currency: string;
}) {
  const plotWidth = WIDTH - PADDING.left - PADDING.right;
  const plotHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const max = Math.max(
    1,
    ...data.map((point) => Math.max(point.realized_revenue, point.booked_revenue)),
  );
  const groupWidth = plotWidth / Math.max(1, data.length);
  const barWidth = Math.min(20, groupWidth * 0.3);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((tick) => tick * max);
  const monthLabels = labelIndexes(data.length, 6);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-primary" />
          Realized revenue
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-slate-300" />
          Booked revenue
        </span>
      </div>
      <svg
        aria-label="Monthly room revenue: realized and booked"
        className="h-auto w-full"
        role="img"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      >
        <title>Monthly room revenue</title>
        <g transform={`translate(${PADDING.left} ${PADDING.top})`}>
          {ticks.map((tick) => {
            const y = scale(tick, max, plotHeight);
            return (
              <g key={tick}>
                <line
                  stroke={GRID}
                  strokeWidth="1"
                  x1="0"
                  x2={plotWidth}
                  y1={y}
                  y2={y}
                />
                <text
                  fill={AXIS_TEXT}
                  fontSize="11"
                  fontWeight="500"
                  textAnchor="end"
                  x="-10"
                  y={y + 4}
                >
                  {formatCompactCurrency(tick, currency)}
                </text>
              </g>
            );
          })}
          <line
            stroke="#cbd5e1"
            strokeWidth="1"
            x1="0"
            x2={plotWidth}
            y1={plotHeight}
            y2={plotHeight}
          />
          {data.map((point, index) => {
            const groupX = index * groupWidth;
            const center = groupX + groupWidth / 2;
            const realizedHeight = (point.realized_revenue / max) * plotHeight;
            const bookedHeight = (point.booked_revenue / max) * plotHeight;
            return (
              <g key={point.month}>
                <rect
                  fill="#cbd5e1"
                  height={bookedHeight}
                  rx="1"
                  width={barWidth}
                  x={center + 1}
                  y={plotHeight - bookedHeight}
                />
                <rect
                  fill="#146b60"
                  height={realizedHeight}
                  rx="1"
                  width={barWidth}
                  x={center - barWidth - 1}
                  y={plotHeight - realizedHeight}
                />
                {monthLabels.includes(index) ? (
                  <text
                    fill={AXIS_TEXT}
                    fontSize="11"
                    fontWeight="500"
                    textAnchor="middle"
                    x={center}
                    y={plotHeight + 24}
                  >
                    {formatMonth(point.month)}
                  </text>
                ) : null}
              </g>
            );
          })}
        </g>
      </svg>
    </div>
  );
}

export function DemandForecastChart({
  history,
  forecast,
  capacity,
}: {
  history: ForecastHistoryPoint[];
  forecast: ForecastPoint[];
  capacity: number;
}) {
  const plotWidth = WIDTH - PADDING.left - PADDING.right;
  const plotHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const total = history.length + forecast.length;
  const step = total > 1 ? plotWidth / (total - 1) : 0;
  const peak = Math.max(
    1,
    capacity * 1.05,
    ...history.map((point) => point.room_nights),
    ...forecast.map((point) => point.upper_bound),
  );
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((tick) => tick * peak);
  const dates = [
    ...history.map((point) => point.date),
    ...forecast.map((point) => point.date),
  ];
  const labelAt = labelIndexes(total, 6);

  function x(index: number) {
    return index * step;
  }

  function pathFor(values: number[], offset: number) {
    return values
      .map((value, index) => {
        const pointX = x(offset + index);
        const pointY = scale(value, peak, plotHeight);
        return `${index === 0 ? "M" : "L"}${pointX.toFixed(1)},${pointY.toFixed(1)}`;
      })
      .join(" ");
  }

  const historyPath = pathFor(
    history.map((point) => point.room_nights),
    0,
  );
  const forecastPath = pathFor(
    [
      ...(history.length
        ? [history[history.length - 1].room_nights]
        : []),
      ...forecast.map((point) => point.predicted_room_nights),
    ],
    history.length ? history.length - 1 : 0,
  );
  const baselinePath = pathFor(
    [
      ...(history.length
        ? [history[history.length - 1].room_nights]
        : []),
      ...forecast.map((point) => point.baseline_room_nights),
    ],
    history.length ? history.length - 1 : 0,
  );
  const band = forecast.length
    ? [
        ...forecast.map((point, index) => {
          const pointX = x(history.length + index);
          return `${index === 0 ? "M" : "L"}${pointX.toFixed(1)},${scale(
            point.upper_bound,
            peak,
            plotHeight,
          ).toFixed(1)}`;
        }),
        ...[...forecast].reverse().map((point, index) => {
          const pointX = x(history.length + forecast.length - 1 - index);
          return `L${pointX.toFixed(1)},${scale(
            point.lower_bound,
            peak,
            plotHeight,
          ).toFixed(1)}`;
        }),
        "Z",
      ].join(" ")
    : "";

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded bg-primary" />
          Realized
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded border-t border-dashed border-primary" />
          Forecast
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-primary/15" />
          80% interval
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded border-t border-dashed border-slate-400" />
          Seasonal naive
        </span>
      </div>
      <svg
        aria-label="Realized and predicted daily room-night demand with intervals"
        className="h-auto w-full"
        role="img"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      >
        <title>Daily room-night demand history and forecast</title>
        <g transform={`translate(${PADDING.left} ${PADDING.top})`}>
          {ticks.map((tick) => {
            const y = scale(tick, peak, plotHeight);
            return (
              <g key={tick}>
                <line stroke={GRID} strokeWidth="1" x1="0" x2={plotWidth} y1={y} y2={y} />
                <text
                  fill={AXIS_TEXT}
                  fontSize="11"
                  fontWeight="500"
                  textAnchor="end"
                  x="-10"
                  y={y + 4}
                >
                  {formatNumber(tick)}
                </text>
              </g>
            );
          })}
          <line
            stroke="#cbd5e1"
            strokeWidth="1"
            x1="0"
            x2={plotWidth}
            y1={plotHeight}
            y2={plotHeight}
          />
          <line
            stroke="#94a3b8"
            strokeDasharray="3 4"
            strokeWidth="1"
            x1="0"
            x2={plotWidth}
            y1={scale(capacity, peak, plotHeight)}
            y2={scale(capacity, peak, plotHeight)}
          />
          {band ? <path d={band} fill="#146b60" fillOpacity="0.12" stroke="none" /> : null}
          {baselinePath ? (
            <path
              d={baselinePath}
              fill="none"
              stroke="#94a3b8"
              strokeDasharray="4 4"
              strokeWidth="1.5"
            />
          ) : null}
          {historyPath ? (
            <path d={historyPath} fill="none" stroke="#146b60" strokeWidth="2" />
          ) : null}
          {forecastPath ? (
            <path
              d={forecastPath}
              fill="none"
              stroke="#146b60"
              strokeDasharray="5 4"
              strokeWidth="2"
            />
          ) : null}
          {labelAt.map((index) => {
            if (!dates[index]) {
              return null;
            }
            return (
              <text
                fill={AXIS_TEXT}
                fontSize="11"
                fontWeight="500"
                key={dates[index]}
                textAnchor={anchor(index, total)}
                x={x(index)}
                y={plotHeight + 24}
              >
                {formatShortDate(dates[index])}
              </text>
            );
          })}
          <text
            fill={AXIS_TEXT}
            fontSize="10"
            textAnchor="end"
            x={plotWidth}
            y={Math.max(10, scale(capacity, peak, plotHeight) - 5)}
          >
            Capacity {formatNumber(capacity)}
          </text>
        </g>
      </svg>
    </div>
  );
}

export function PricingRateChart({
  data,
  currency,
}: {
  data: PricingRecommendation[];
  currency: string;
}) {
  const plotWidth = WIDTH - PADDING.left - PADDING.right;
  const plotHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const reference = data.map((point) => point.reference_rate);
  const recommended = data.map((point) => point.recommended_rate);
  const peak = Math.max(1, ...reference, ...recommended);
  const domain = peak * 1.1;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((tick) => tick * domain);
  const dateLabels = labelIndexes(data.length);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded border-t border-dashed border-slate-400" />
          Reference rate
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded bg-primary" />
          Recommended rate
        </span>
      </div>
      <svg
        aria-label="Daily reference and recommended room rates"
        className="h-auto w-full"
        role="img"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      >
        <title>Daily reference and recommended room rates</title>
        <g transform={`translate(${PADDING.left} ${PADDING.top})`}>
          {ticks.map((tick) => {
            const y = scale(tick, domain, plotHeight);
            return (
              <g key={tick}>
                <line stroke={GRID} strokeWidth="1" x1="0" x2={plotWidth} y1={y} y2={y} />
                <text
                  fill={AXIS_TEXT}
                  fontSize="11"
                  fontWeight="500"
                  textAnchor="end"
                  x="-10"
                  y={y + 4}
                >
                  {formatCompactCurrency(tick, currency)}
                </text>
              </g>
            );
          })}
          <line
            stroke="#cbd5e1"
            strokeWidth="1"
            x1="0"
            x2={plotWidth}
            y1={plotHeight}
            y2={plotHeight}
          />
          <path
            d={linePath(reference, domain, plotWidth, plotHeight)}
            fill="none"
            stroke="#94a3b8"
            strokeDasharray="4 4"
            strokeWidth="1.5"
          />
          <path
            d={linePath(recommended, domain, plotWidth, plotHeight)}
            fill="none"
            stroke="#146b60"
            strokeWidth="2"
          />
          {dateLabels.map((index) => {
            if (!data[index]) {
              return null;
            }
            return (
              <text
                fill={AXIS_TEXT}
                fontSize="11"
                fontWeight="500"
                key={data[index].date}
                textAnchor={anchor(index, data.length)}
                x={
                  data.length > 1
                    ? (index * plotWidth) / (data.length - 1)
                    : plotWidth / 2
                }
                y={plotHeight + 24}
              >
                {formatShortDate(data[index].date)}
              </text>
            );
          })}
        </g>
      </svg>
    </div>
  );
}

export function RevenueBar({
  value,
  max,
}: {
  value: number;
  max: number;
}) {
  const width = max > 0 ? Math.max(2, Math.round((value / max) * 100)) : 0;
  return (
    <span className="flex items-center gap-2">
      <span className="h-1.5 w-full max-w-24 overflow-hidden rounded-full bg-line">
        <span
          className="block h-full rounded-full bg-primary"
          style={{ width: `${width}%` }}
        />
      </span>
    </span>
  );
}
