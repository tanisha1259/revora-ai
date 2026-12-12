import Link from "next/link";

import {
  AgentIcon,
  AnalyticsIcon,
  ArrowIcon,
  CancellationIcon,
  CheckIcon,
  ForecastIcon,
  HotelIcon,
  IsolationIcon,
  LogoMark,
  PricingIcon,
  ShieldIcon,
} from "@/components/icons";

const capabilities = [
  {
    icon: ForecastIcon,
    title: "Demand forecasting",
    description:
      "Daily demand views with baselines, confidence intervals, and rolling-origin evaluation.",
  },
  {
    icon: PricingIcon,
    title: "Constrained pricing",
    description:
      "Rate recommendations that respect floors, ceilings, and maximum daily change limits.",
  },
  {
    icon: CancellationIcon,
    title: "Cancellation intelligence",
    description:
      "Booking-level risk with the factors behind each estimate and no double-counted exposure.",
  },
  {
    icon: AnalyticsIcon,
    title: "Revenue analytics",
    description:
      "Occupancy, ADR, and RevPAR calculated from one clear inventory denominator.",
  },
  {
    icon: HotelIcon,
    title: "Portfolio structure",
    description:
      "Organizations, hotels, room types, and policies organized for multi-property teams.",
  },
  {
    icon: AgentIcon,
    title: "Revenue review",
    description:
      "A guided review workflow where every number comes from deterministic services.",
  },
];

const workflow = [
  ["01", "Ingest", "Upload booking data through a validated CSV workflow with clear error reporting."],
  ["02", "Measure", "Separate realized, booked, and forecast occupancy instead of blending them."],
  ["03", "Decide", "Compare constrained pricing scenarios with explicit assumptions and evidence."],
  ["04", "Approve", "A revenue manager reviews and approves before anything becomes active."],
];

export default function Home() {
  return (
    <div className="min-h-screen bg-canvas">
      <header className="sticky top-0 z-30 border-b border-line bg-surface">
        <div className="mx-auto flex h-16 w-full max-w-7xl items-center justify-between px-5 lg:px-8">
          <Link href="/" className="flex items-center gap-3" aria-label="Revora AI home">
            <LogoMark className="h-8 w-8" />
            <span className="text-base font-semibold tracking-tight text-ink">Revora AI</span>
          </Link>

          <nav className="hidden items-center gap-7 text-sm text-muted md:flex">
            <a className="transition hover:text-ink" href="#capabilities">
              Platform
            </a>
            <a className="transition hover:text-ink" href="#workflow">
              Workflow
            </a>
            <a className="transition hover:text-ink" href="#principles">
              Principles
            </a>
            <Link className="font-medium text-primary transition hover:text-primary-hover" href="/demo">
              Explore demo
            </Link>
          </nav>

          <div className="flex items-center gap-2">
            <Link
              className="hidden rounded-md px-3 py-2 text-sm font-medium text-muted transition hover:text-ink sm:inline-flex"
              href="/login"
            >
              Sign in
            </Link>
            <Link
              className="inline-flex items-center gap-2 rounded-md bg-primary px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-primary-hover"
              href="/signup"
            >
              Start with Revora
              <ArrowIcon className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="border-b border-line bg-surface">
          <div className="mx-auto grid w-full max-w-7xl gap-12 px-5 py-16 lg:grid-cols-[1.02fr_0.98fr] lg:items-center lg:px-8 lg:py-24">
            <div>
              <div className="inline-flex items-center gap-2 rounded-md border border-line bg-canvas px-3 py-1.5 text-xs font-medium text-muted">
                <span className="h-1.5 w-1.5 rounded-full bg-primary" />
                Revenue intelligence for hospitality teams
              </div>

              <h1 className="mt-6 max-w-2xl text-4xl font-semibold leading-[1.08] tracking-[-0.035em] text-ink sm:text-5xl">
                Predict demand. Optimize pricing. Maximize revenue.
              </h1>

              <p className="mt-6 max-w-xl text-base leading-7 text-muted">
                Revora AI brings booking analytics, forecasting, cancellation risk, and
                constrained pricing into one workspace. Every metric is calculated, every
                recommendation shows its evidence, and every pricing decision stays under human
                control.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <Link
                  className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-5 py-3 text-sm font-semibold text-white transition hover:bg-primary-hover"
                  href="/signup"
                >
                  Create your workspace
                  <ArrowIcon className="h-4 w-4" />
                </Link>
                <Link
                  className="inline-flex items-center justify-center gap-2 rounded-md border border-line bg-surface px-5 py-3 text-sm font-semibold text-ink transition hover:border-line-strong hover:bg-canvas"
                  href="/demo"
                >
                  Explore the interactive demo
                  <ArrowIcon className="h-4 w-4" />
                </Link>
                <Link
                  className="inline-flex items-center justify-center rounded-md px-2 py-3 text-sm font-medium text-muted transition hover:text-ink sm:px-3"
                  href="/login"
                >
                  Sign in to Revora
                </Link>
              </div>

              <div className="mt-8 flex flex-wrap gap-x-6 gap-y-3 text-sm text-muted">
                {["Deterministic metrics", "Human approval", "Tenant-isolated by design"].map(
                  (item) => (
                    <span className="inline-flex items-center gap-2" key={item}>
                      <CheckIcon className="h-4 w-4 text-primary" />
                      {item}
                    </span>
                  ),
                )}
              </div>
            </div>

            <div className="rounded-lg border border-line bg-canvas p-2 shadow-sm">
              <div className="rounded-md border border-line bg-surface">
                <div className="flex items-center justify-between border-b border-line px-5 py-4">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-[0.14em] text-muted">
                      Workspace preview
                    </p>
                    <p className="mt-1 text-sm font-semibold text-ink">Revenue overview</p>
                  </div>
                  <span className="rounded border border-line px-2 py-1 text-[11px] font-medium text-muted">
                    No data imported
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-px border-b border-line bg-line sm:grid-cols-4">
                  {["Occupancy", "ADR", "RevPAR", "Forecast"].map((label) => (
                    <div className="bg-surface px-4 py-4" key={label}>
                      <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
                        {label}
                      </p>
                      <p className="tabular mt-2 text-xl font-semibold text-ink">—</p>
                      <p className="mt-1 text-[11px] text-muted">Awaiting data</p>
                    </div>
                  ))}
                </div>

                <div className="px-5 py-5">
                  <div className="flex items-center justify-between text-xs font-medium text-muted">
                    <span>Forecast horizon</span>
                    <span>Next 90 days</span>
                  </div>
                  <div className="mt-3 flex h-28 items-end gap-1.5 rounded border border-line bg-canvas px-3 pb-3">
                    {[32, 38, 30, 44, 50, 42, 56, 48, 60, 54, 64, 58].map((height, index) => (
                      <div
                        className="flex-1 rounded-t-sm bg-line-strong/60"
                        key={index}
                        style={{ height: `${height}%` }}
                      />
                    ))}
                  </div>
                  <p className="mt-3 text-xs leading-5 text-muted">
                    Forecast charts populate after booking data is imported. Revora does not
                    display invented hotel results.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto w-full max-w-7xl px-5 py-16 lg:px-8 lg:py-20" id="capabilities">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">
              Platform
            </p>
            <h2 className="mt-3 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
              One revenue workflow, built around evidence
            </h2>
            <p className="mt-4 text-sm leading-6 text-muted">
              Revora is intentionally modular. Each capability works with deterministic
              calculations, and the language model remains optional.
            </p>
          </div>

          <div className="mt-10 divide-y divide-line rounded-lg border border-line bg-surface">
            {capabilities.map((feature) => {
              const Icon = feature.icon;
              return (
                <div
                  className="grid gap-3 px-5 py-5 sm:grid-cols-[2.5rem_1fr] sm:items-start lg:grid-cols-[2.5rem_15rem_1fr]"
                  key={feature.title}
                >
                  <div className="flex h-9 w-9 items-center justify-center rounded-md border border-line bg-canvas text-primary">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-semibold text-ink">{feature.title}</h3>
                  <p className="text-sm leading-6 text-muted">{feature.description}</p>
                </div>
              );
            })}
          </div>
        </section>

        <section className="border-y border-line bg-surface" id="workflow">
          <div className="mx-auto grid w-full max-w-7xl gap-12 px-5 py-16 lg:grid-cols-[0.85fr_1.15fr] lg:px-8 lg:py-20">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">
                Workflow
              </p>
              <h2 className="mt-3 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
                From booking data to an approved decision
              </h2>
              <p className="mt-4 max-w-md text-sm leading-6 text-muted">
                Analysis, recommendation, and approval stay separate. That separation keeps the
                revenue workflow auditable and prevents generated text from becoming the source
                of financial truth.
              </p>
              <div className="mt-6 rounded-md border border-line bg-warning-soft p-4">
                <p className="flex items-center gap-2 text-sm font-semibold text-warning">
                  <ShieldIcon className="h-4 w-4" />
                  Human-in-the-loop by design
                </p>
                <p className="mt-2 text-sm leading-6 text-muted">
                  A recommendation becomes active only after an authorized revenue manager
                  approves it.
                </p>
              </div>
            </div>

            <ol className="divide-y divide-line rounded-lg border border-line">
              {workflow.map(([step, title, description]) => (
                <li className="grid gap-2 bg-surface px-5 py-5 sm:grid-cols-[3rem_9rem_1fr]" key={step}>
                  <span className="tabular text-xs font-semibold text-primary">{step}</span>
                  <span className="text-sm font-semibold text-ink">{title}</span>
                  <span className="text-sm leading-6 text-muted">{description}</span>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto w-full max-w-7xl px-5 py-16 lg:px-8 lg:py-20" id="principles">
          <div className="grid gap-10 lg:grid-cols-2 lg:items-start">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">
                Principles
              </p>
              <h2 className="mt-3 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
                Built for revenue teams that need to trust the numbers
              </h2>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              {[
                {
                  icon: IsolationIcon,
                  title: "Tenant isolation",
                  body: "Organization-scoped authorization, database constraints, and row-level security.",
                },
                {
                  icon: AnalyticsIcon,
                  title: "Defined metrics",
                  body: "Occupancy, ADR, and RevPAR use explicit denominators and stored precision.",
                },
                {
                  icon: ShieldIcon,
                  title: "Honest assumptions",
                  body: "Elasticity and data provenance are labelled rather than presented as facts.",
                },
                {
                  icon: CheckIcon,
                  title: "Auditable decisions",
                  body: "Approvals are recorded and recommendations keep their calculation evidence.",
                },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <div className="rounded-md border border-line bg-surface p-5" key={item.title}>
                    <Icon className="h-5 w-5 text-primary" />
                    <h3 className="mt-3 text-sm font-semibold text-ink">{item.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-muted">{item.body}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <section className="border-t border-line bg-ink">
          <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-5 py-10 sm:flex-row sm:items-center sm:justify-between lg:px-8">
            <div>
              <p className="text-sm font-semibold text-white">Start with a clean revenue workspace</p>
              <p className="mt-1 text-sm text-slate-300">
                Create an organization, invite your team, and prepare for your first data import.
              </p>
            </div>
            <Link
              className="inline-flex items-center justify-center gap-2 rounded-md bg-white px-5 py-3 text-sm font-semibold text-ink transition hover:bg-primary-soft"
              href="/signup"
            >
              Create account
              <ArrowIcon className="h-4 w-4" />
            </Link>
          </div>
        </section>
      </main>

      <footer className="bg-surface">
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-3 px-5 py-6 text-sm text-muted sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <div className="flex items-center gap-2.5">
            <LogoMark className="h-6 w-6" />
            <span className="font-medium text-ink">Revora AI</span>
          </div>
          <p>Hotel revenue intelligence. Deterministic metrics, human approval.</p>
        </div>
      </footer>
    </div>
  );
}
