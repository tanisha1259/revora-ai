import { ApiStatus } from "@/components/api-status";
import {
  AgentIcon,
  ArrowIcon,
  AuditIcon,
  CancellationIcon,
  CheckIcon,
  ForecastIcon,
  IsolationIcon,
  LogoMark,
  PricingIcon,
} from "@/components/icons";

const features = [
  {
    icon: ForecastIcon,
    title: "Demand forecasting",
    description:
      "Turn historical booking patterns into daily demand forecasts with baselines, confidence intervals, and honest model evaluation.",
  },
  {
    icon: PricingIcon,
    title: "Constrained pricing",
    description:
      "Explore recommended rates inside rate floors, ceilings, and change limits. Every proposal carries its calculation evidence.",
  },
  {
    icon: CancellationIcon,
    title: "Cancellation intelligence",
    description:
      "Estimate booking-level cancellation risk and surface the factors behind each prediction, without double-counting risk.",
  },
  {
    icon: AgentIcon,
    title: "Agentic revenue review",
    description:
      "LangGraph coordinates analysis, diagnosis, and recommendation drafting. Deterministic tools own every number.",
  },
  {
    icon: IsolationIcon,
    title: "Tenant isolation",
    description:
      "Organization-scoped authorization, database constraints, and row-level security are designed in from the authentication milestone.",
  },
  {
    icon: AuditIcon,
    title: "Explainable approvals",
    description:
      "Pending recommendations are persisted before human review. Approvals and rejections produce an append-only audit trail.",
  },
];

const workflow = [
  {
    step: "01",
    title: "Ingest",
    description:
      "Upload booking data through a validated CSV workflow. Duplicate imports are safe, and data quality issues are reported clearly.",
  },
  {
    step: "02",
    title: "Measure",
    description:
      "Compute realized occupancy, ADR, RevPAR, cancellation rates, and future booked occupancy as separate, labelled measures.",
  },
  {
    step: "03",
    title: "Forecast and optimize",
    description:
      "Compare a trained model against a baseline, then run constrained pricing scenarios with explicit elasticity assumptions.",
  },
  {
    step: "04",
    title: "Review and approve",
    description:
      "A revenue manager reviews the evidence, approves or rejects the recommendation, and the decision is recorded for audit.",
  },
];

const guardrails = [
  "Deterministic metrics and pricing calculations",
  "LLM optional at every step",
  "Synthetic, uploaded, public, and simulated data labelled separately",
  "Price elasticity treated as an assumption, not a learned fact",
  "Human approval required before a recommendation becomes active",
  "No invented customers, results, or model-performance claims",
];

export default function Home() {
  return (
    <div className="relative min-h-screen overflow-hidden">
      <div className="pointer-events-none absolute inset-0 hero-glow" />
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[38rem] grid-fade opacity-60" />

      <header className="relative z-20 border-b border-white/5">
        <div className="mx-auto flex h-20 w-full max-w-7xl items-center justify-between px-6 lg:px-8">
          <a href="#" className="flex items-center gap-3" aria-label="Revora AI home">
            <LogoMark />
            <span className="text-lg font-semibold tracking-tight text-white">Revora AI</span>
          </a>

          <nav className="hidden items-center gap-8 text-sm text-slate-300 md:flex">
            <a className="transition hover:text-white" href="#features">
              Features
            </a>
            <a className="transition hover:text-white" href="#workflow">
              Workflow
            </a>
            <a className="transition hover:text-white" href="#guardrails">
              Responsible AI
            </a>
            <a className="transition hover:text-white" href="#status">
              Status
            </a>
          </nav>

          <a
            className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-4 py-2 text-sm font-medium text-emerald-200 transition hover:border-emerald-300/50 hover:bg-emerald-400/15"
            href="#features"
          >
            Explore the platform
            <ArrowIcon className="h-4 w-4" />
          </a>
        </div>
      </header>

      <main className="relative z-10">
        <section className="mx-auto grid w-full max-w-7xl gap-14 px-6 pb-24 pt-20 lg:grid-cols-[1.05fr_0.95fr] lg:items-center lg:px-8 lg:pb-32 lg:pt-28">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-300">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 pulse-soft" />
              Agentic revenue intelligence for hotels
            </div>

            <h1 className="mt-7 max-w-3xl text-5xl font-semibold tracking-[-0.045em] text-white sm:text-6xl lg:text-7xl">
              Predict demand.
              <br />
              <span className="bg-gradient-to-r from-emerald-300 via-teal-200 to-cyan-200 bg-clip-text text-transparent">
                Optimize pricing.
              </span>
              <br />
              Maximize revenue.
            </h1>

            <p className="mt-7 max-w-2xl text-lg leading-8 text-slate-300">
              Revora AI brings forecasting, cancellation intelligence, and constrained pricing
              recommendations into one explainable workspace for hotel revenue teams. Every
              number is computed by deterministic services. Every recommendation can be
              reviewed by a human.
            </p>

            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <a
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-400 px-6 py-3.5 text-sm font-semibold text-emerald-950 shadow-lg shadow-emerald-950/30 transition hover:bg-emerald-300"
                href="#features"
              >
                See the capability preview
                <ArrowIcon className="h-4 w-4" />
              </a>
              <a
                className="inline-flex items-center justify-center rounded-xl border border-white/10 bg-white/5 px-6 py-3.5 text-sm font-semibold text-white transition hover:border-white/20 hover:bg-white/10"
                href="#workflow"
              >
                How the workflow fits together
              </a>
            </div>

            <div className="mt-10 flex flex-wrap gap-x-6 gap-y-3 text-sm text-slate-400">
              {["Deterministic metrics", "Human approval", "LLM optional"].map((item) => (
                <span className="inline-flex items-center gap-2" key={item}>
                  <CheckIcon className="h-4 w-4 text-emerald-300" />
                  {item}
                </span>
              ))}
            </div>
          </div>

          <div className="relative">
            <div className="absolute -inset-6 rounded-[2rem] bg-emerald-400/10 blur-3xl" />
            <div className="relative overflow-hidden rounded-[1.75rem] border border-white/10 card-sheen p-5 shadow-2xl shadow-slate-950/60">
              <div className="flex items-center justify-between border-b border-white/10 pb-4">
                <div>
                  <p className="text-xs font-medium uppercase tracking-[0.18em] text-slate-400">
                    Revenue workspace
                  </p>
                  <p className="mt-1 text-sm font-semibold text-white">Decision preview</p>
                </div>
                <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-2.5 py-1 text-[11px] font-medium text-emerald-200">
                  M0 foundation
                </span>
              </div>

              <div className="mt-5 grid gap-3">
                {[
                  {
                    label: "Forecast",
                    detail: "Daily demand with p10 / p50 / p90 intervals",
                    tone: "text-emerald-300",
                  },
                  {
                    label: "Guardrails",
                    detail: "Rate floor, ceiling, and change limits checked",
                    tone: "text-teal-300",
                  },
                  {
                    label: "Evidence",
                    detail: "Forecast drivers, constraints, and assumptions attached",
                    tone: "text-cyan-300",
                  },
                  {
                    label: "Approval",
                    detail: "Human decision required before activation",
                    tone: "text-amber-300",
                  },
                ].map((row) => (
                  <div
                    className="flex items-start gap-3 rounded-xl border border-white/5 bg-slate-950/40 p-3.5"
                    key={row.label}
                  >
                    <span className={`mt-1 h-2 w-2 shrink-0 rounded-full bg-current ${row.tone}`} />
                    <div>
                      <p className="text-sm font-medium text-white">{row.label}</p>
                      <p className="mt-0.5 text-xs leading-5 text-slate-400">{row.detail}</p>
                    </div>
                  </div>
                ))}
              </div>

              <div className="mt-5" id="status">
                <ApiStatus />
              </div>

              <p className="mt-4 text-[11px] leading-5 text-slate-500">
                Preview only. Revora AI does not display invented hotel results, customer
                claims, or model-performance metrics.
              </p>
            </div>
          </div>
        </section>

        <section className="border-y border-white/5 bg-slate-950/50" id="features">
          <div className="mx-auto w-full max-w-7xl px-6 py-24 lg:px-8">
            <div className="max-w-3xl">
              <p className="text-sm font-medium uppercase tracking-[0.2em] text-emerald-300">
                Capability preview
              </p>
              <h2 className="mt-4 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                A revenue workflow built around evidence
              </h2>
              <p className="mt-4 text-base leading-7 text-slate-400">
                Revora AI is designed to connect the full loop: data ingestion, deterministic
                analytics, forecasting, constrained optimization, agentic analysis, and human
                approval. The platform is intentionally modular so each layer can be tested and
                trusted on its own.
              </p>
            </div>

            <div className="mt-12 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {features.map((feature) => {
                const Icon = feature.icon;
                return (
                  <article
                    className="group rounded-2xl border border-white/10 bg-white/[0.03] p-6 transition hover:-translate-y-0.5 hover:border-emerald-400/25 hover:bg-white/[0.05]"
                    key={feature.title}
                  >
                    <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-emerald-400/20 bg-emerald-400/10 text-emerald-300">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="mt-5 text-base font-semibold text-white">{feature.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-slate-400">{feature.description}</p>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        <section className="mx-auto w-full max-w-7xl px-6 py-24 lg:px-8" id="workflow">
          <div className="grid gap-12 lg:grid-cols-[0.9fr_1.1fr] lg:items-start">
            <div className="lg:sticky lg:top-28">
              <p className="text-sm font-medium uppercase tracking-[0.2em] text-emerald-300">
                Workflow
              </p>
              <h2 className="mt-4 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                From booking data to an approved decision
              </h2>
              <p className="mt-4 text-base leading-7 text-slate-400">
                The product is designed to keep analysis, recommendation, and approval as
                separate steps. That separation is what makes the system auditable and keeps an
                LLM from becoming the source of financial truth.
              </p>
              <div className="mt-8 rounded-2xl border border-amber-300/15 bg-amber-300/[0.04] p-5">
                <p className="text-sm font-medium text-amber-200">Human-in-the-loop by design</p>
                <p className="mt-2 text-sm leading-6 text-amber-100/70">
                  Pending recommendations are stored before the approval step. A recommendation
                  becomes active only after an authorized revenue manager approves it.
                </p>
              </div>
            </div>

            <div className="grid gap-3">
              {workflow.map((item) => (
                <article
                  className="flex gap-5 rounded-2xl border border-white/10 bg-white/[0.03] p-6"
                  key={item.step}
                >
                  <span className="font-mono text-sm text-emerald-300">{item.step}</span>
                  <div>
                    <h3 className="text-base font-semibold text-white">{item.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-slate-400">{item.description}</p>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="border-y border-white/5 bg-slate-950/50" id="guardrails">
          <div className="mx-auto grid w-full max-w-7xl gap-12 px-6 py-24 lg:grid-cols-2 lg:items-center lg:px-8">
            <div>
              <p className="text-sm font-medium uppercase tracking-[0.2em] text-emerald-300">
                Responsible AI
              </p>
              <h2 className="mt-4 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                Built to show its work
              </h2>
              <p className="mt-4 text-base leading-7 text-slate-400">
                Revenue decisions need more than a fluent answer. Revora AI separates
                calculation from narration, labels data provenance, and keeps the LLM optional.
                If the provider is unavailable, the core product still works.
              </p>
              <div className="mt-8 rounded-2xl border border-white/10 bg-white/[0.03] p-5">
                <p className="text-sm font-medium text-white">Data reality</p>
                <p className="mt-2 text-sm leading-6 text-slate-400">
                  Historical bookings do not contain competitor rates, room inventory, or
                  causal price elasticity. Revora AI treats those as explicit inputs or
                  assumptions and never presents them as learned facts.
                </p>
              </div>
            </div>

            <ul className="grid gap-3">
              {guardrails.map((item) => (
                <li
                  className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3.5 text-sm text-slate-300"
                  key={item}
                >
                  <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="mx-auto w-full max-w-7xl px-6 py-24 lg:px-8">
          <div className="relative overflow-hidden rounded-3xl border border-emerald-400/20 bg-gradient-to-br from-emerald-400/10 via-slate-900 to-slate-950 p-8 sm:p-12">
            <div className="absolute -right-20 -top-20 h-64 w-64 rounded-full bg-emerald-400/10 blur-3xl" />
            <div className="relative max-w-3xl">
              <p className="text-sm font-medium uppercase tracking-[0.2em] text-emerald-300">
                The foundation is live
              </p>
              <h2 className="mt-4 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                An early, honest build of a serious revenue platform
              </h2>
              <p className="mt-4 text-base leading-7 text-slate-300">
                M0 delivers the landing page, API foundation, health checks, structured errors,
                and automated tests. Authentication, analytics, forecasting, pricing, and
                agentic workflows follow in reviewed milestones.
              </p>
              <div className="mt-7 flex flex-col gap-3 sm:flex-row">
                <a
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-50"
                  href="#features"
                >
                  Review the capabilities
                  <ArrowIcon className="h-4 w-4" />
                </a>
                <a
                  className="inline-flex items-center justify-center rounded-xl border border-white/15 px-5 py-3 text-sm font-semibold text-white transition hover:bg-white/5"
                  href="#status"
                >
                  Check API connectivity
                </a>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-white/5">
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-4 px-6 py-8 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <div className="flex items-center gap-2.5">
            <LogoMark className="h-6 w-6" />
            <span className="font-medium text-slate-300">Revora AI</span>
          </div>
          <p>Hotel revenue intelligence. Built with deterministic metrics and human approval.</p>
        </div>
      </footer>
    </div>
  );
}
