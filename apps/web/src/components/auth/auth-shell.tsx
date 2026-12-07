import Link from "next/link";

import { CheckIcon, LogoMark } from "@/components/icons";

export function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  footer: React.ReactNode;
}) {
  return (
    <div className="grid min-h-screen bg-canvas lg:grid-cols-[0.92fr_1.08fr]">
      <aside className="hidden border-r border-line bg-ink px-10 py-10 lg:flex lg:flex-col lg:justify-between">
        <Link href="/" className="flex items-center gap-3" aria-label="Revora AI home">
          <LogoMark className="h-8 w-8" />
          <span className="text-base font-semibold tracking-tight text-white">Revora AI</span>
        </Link>

        <div className="max-w-md">
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-teal-200">
            Hotel revenue intelligence
          </p>
          <h2 className="mt-4 text-3xl font-semibold leading-tight tracking-tight text-white">
            A revenue workspace built around evidence.
          </h2>
          <p className="mt-4 text-sm leading-6 text-slate-300">
            Bring demand forecasts, cancellation risk, and constrained pricing into one place.
            Every number is calculated; every recommendation stays under review.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-slate-200">
            {[
              "Organization-scoped access and tenant isolation",
              "Deterministic metrics and transparent assumptions",
              "Human approval before pricing becomes active",
            ].map((item) => (
              <li className="flex gap-3" key={item}>
                <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-teal-200" />
                {item}
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs text-slate-400">Predict demand. Optimize pricing. Maximize revenue.</p>
      </aside>

      <main className="flex items-center justify-center px-5 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <Link
            href="/"
            className="mb-8 inline-flex items-center gap-2.5 lg:hidden"
            aria-label="Revora AI home"
          >
            <LogoMark className="h-8 w-8" />
            <span className="text-base font-semibold text-ink">Revora AI</span>
          </Link>

          <h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>
          <p className="mt-2 text-sm leading-6 text-muted">{subtitle}</p>

          <div className="mt-7 rounded-lg border border-line bg-surface p-6 shadow-sm">
            {children}
          </div>

          <div className="mt-5 text-sm text-muted">{footer}</div>
        </div>
      </main>
    </div>
  );
}
