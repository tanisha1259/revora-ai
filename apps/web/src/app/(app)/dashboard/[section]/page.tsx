import Link from "next/link";
import { notFound } from "next/navigation";

import {
  AgentIcon,
  AnalyticsIcon,
  ArrowIcon,
  ForecastIcon,
  HotelIcon,
  PricingIcon,
} from "@/components/icons";

const modules = {
  hotels: {
    title: "Hotels",
    description:
      "Define properties, room counts, room types, and the reporting context used by revenue metrics.",
    icon: HotelIcon,
    capabilities: [
      "Hotel and room-type records",
      "Room inventory and reporting timezone",
      "Role-based access for property teams",
    ],
    milestone: "Planned for M2",
  },
  analytics: {
    title: "Analytics",
    description:
      "Review realized occupancy, ADR, and RevPAR with a clear inventory denominator and data-quality checks.",
    icon: AnalyticsIcon,
    capabilities: [
      "Daily revenue metrics",
      "Realized versus future booked occupancy",
      "Data-quality exceptions and source labels",
    ],
    milestone: "Planned for M4",
  },
  forecasting: {
    title: "Forecasting",
    description:
      "Compare a trained demand model with a seasonal baseline using rolling-origin backtests.",
    icon: ForecastIcon,
    capabilities: [
      "Baseline and trained forecast comparison",
      "p10 / p50 / p90 intervals",
      "Forecast horizon and model version",
    ],
    milestone: "Planned for M5",
  },
  pricing: {
    title: "Pricing",
    description:
      "Evaluate constrained rate recommendations with explicit elasticity assumptions and full evidence.",
    icon: PricingIcon,
    capabilities: [
      "Rate floors, ceilings, and change limits",
      "What-if pricing simulations",
      "Recommendation evidence and approval",
    ],
    milestone: "Planned for M7",
  },
  "ai-insights": {
    title: "AI Insights",
    description:
      "Use a guided revenue review to explain structured analytics. Deterministic tools own every number.",
    icon: AgentIcon,
    capabilities: [
      "Allowlisted analysis tools",
      "Evidence-based explanations",
      "Template fallback when the LLM is unavailable",
    ],
    milestone: "Planned for M8",
  },
} as const;

type SectionKey = keyof typeof modules;

export const instant = false;

export default async function ModulePage({
  params,
}: {
  params: Promise<{ section: string }>;
}) {
  const { section } = await params;
  if (!(section in modules)) {
    notFound();
  }

  const page = modules[section as SectionKey];
  const Icon = page.icon;

  return (
    <div className="space-y-8">
      <div>
        <nav className="flex items-center gap-2 text-xs text-muted" aria-label="Breadcrumb">
          <Link className="hover:text-ink" href="/dashboard">
            Overview
          </Link>
          <span aria-hidden="true">/</span>
          <span className="text-ink">{page.title}</span>
        </nav>
        <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex gap-4">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-line bg-surface text-primary">
              <Icon className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-ink">{page.title}</h1>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">{page.description}</p>
            </div>
          </div>
          <span className="inline-flex w-fit items-center rounded border border-line bg-surface px-2.5 py-1 text-xs font-medium text-muted">
            {page.milestone}
          </span>
        </div>
      </div>

      <section className="rounded-lg border border-line bg-surface">
        <div className="border-b border-line px-5 py-5">
          <h2 className="text-sm font-semibold text-ink">Not available in this milestone</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Revora AI is being delivered in reviewed milestones. This module has no data or
            controls yet, and no placeholder metrics are shown.
          </p>
        </div>
        <div className="px-5 py-5">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Intended capabilities
          </p>
          <ul className="mt-3 space-y-2.5">
            {page.capabilities.map((capability) => (
              <li className="flex items-start gap-2.5 text-sm text-ink" key={capability}>
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
                {capability}
              </li>
            ))}
          </ul>
        </div>
        <div className="border-t border-line bg-canvas px-5 py-3">
          <Link
            className="inline-flex items-center gap-2 text-sm font-medium text-primary hover:underline"
            href="/dashboard"
          >
            Return to overview
            <ArrowIcon className="h-4 w-4" />
          </Link>
        </div>
      </section>
    </div>
  );
}
