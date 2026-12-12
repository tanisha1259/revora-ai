"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { LogoutButton } from "@/components/app/logout-button";
import {
  AgentIcon,
  AnalyticsIcon,
  CalendarIcon,
  CancellationIcon,
  ForecastIcon,
  HotelIcon,
  IsolationIcon,
  LogoMark,
  MenuIcon,
  OverviewIcon,
  PricingIcon,
  ShieldIcon,
} from "@/components/icons";

const navigation = [
  { label: "Overview", href: "/dashboard", icon: OverviewIcon, soon: false },
  { label: "Hotels", href: "/dashboard/hotels", icon: HotelIcon, soon: false },
  { label: "Reservations", href: "/dashboard/reservations", icon: CalendarIcon, soon: false },
  { label: "Analytics", href: "/dashboard/analytics", icon: AnalyticsIcon, soon: false },
  { label: "Forecasting", href: "/dashboard/forecasting", icon: ForecastIcon, soon: false },
  {
    label: "Cancellation risk",
    href: "/dashboard/cancellation",
    icon: CancellationIcon,
    soon: false,
  },
  { label: "Pricing", href: "/dashboard/pricing", icon: PricingIcon, soon: false },
  { label: "AI Insights", href: "/dashboard/ai-insights", icon: AgentIcon, soon: false },
  { label: "Integrations", href: "/dashboard/integrations", icon: ShieldIcon, soon: false },
  { label: "Settings", href: "/dashboard/settings", icon: IsolationIcon, soon: false },
];

function initials(name: string | null | undefined, email: string | null | undefined) {
  const source = name?.trim() || email?.split("@")[0] || "User";
  return source
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav className="space-y-0.5" aria-label="Workspace navigation">
      {navigation.map((item) => {
        const Icon = item.icon;
        const active =
          item.href === "/dashboard"
            ? pathname === item.href
            : pathname.startsWith(item.href);

        return (
          <Link
            aria-current={active ? "page" : undefined}
            className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm transition ${
              active
                ? "bg-primary-soft font-medium text-primary"
                : "text-muted hover:bg-canvas hover:text-ink"
            }`}
            href={item.href}
            key={item.href}
            onClick={onNavigate}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span className="flex-1">{item.label}</span>
            {item.soon ? (
              <span className="rounded border border-line px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-muted">
                Soon
              </span>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );
}

export function DashboardShell({
  organization,
  user,
  children,
}: {
  organization: { name: string; role: string };
  user: { email: string | null; fullName: string | null };
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const displayName = user.fullName || user.email || "Revora user";

  return (
    <div className="min-h-screen bg-canvas lg:flex">
      <aside className="hidden w-64 shrink-0 border-r border-line bg-surface lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <div className="border-b border-line px-5 py-5">
          <Link href="/" className="flex items-center gap-2.5" aria-label="Revora AI home">
            <LogoMark className="h-7 w-7" />
            <span className="text-sm font-semibold tracking-tight text-ink">Revora AI</span>
          </Link>
        </div>

        <div className="border-b border-line px-5 py-4">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
            Organization
          </p>
          <p className="mt-1 truncate text-sm font-semibold text-ink" title={organization.name}>
            {organization.name}
          </p>
          <p className="mt-0.5 text-xs capitalize text-muted">{organization.role}</p>
        </div>

        <div className="flex-1 px-3 py-4">
          <NavLinks />
        </div>

        <div className="border-t border-line p-4">
          <div className="mb-3 flex items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded bg-primary-soft text-xs font-semibold text-primary">
              {initials(user.fullName, user.email)}
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-ink">{displayName}</p>
              <p className="truncate text-xs text-muted">{user.email}</p>
            </div>
          </div>
          <LogoutButton />
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 border-b border-line bg-surface lg:hidden">
          <div className="flex h-14 items-center justify-between px-4">
            <Link href="/" className="flex items-center gap-2.5">
              <LogoMark className="h-7 w-7" />
              <span className="text-sm font-semibold text-ink">Revora AI</span>
            </Link>
            <button
              aria-expanded={mobileOpen}
              aria-label="Toggle navigation"
              className="rounded-md border border-line p-2 text-muted hover:bg-canvas hover:text-ink"
              onClick={() => setMobileOpen((open) => !open)}
              type="button"
            >
              <MenuIcon className="h-4 w-4" />
            </button>
          </div>
          <div className="border-t border-line px-4 py-3">
            <p className="truncate text-sm font-semibold text-ink">{organization.name}</p>
            <p className="text-xs capitalize text-muted">{organization.role}</p>
          </div>
          {mobileOpen ? (
            <div className="border-t border-line px-3 py-3">
              <NavLinks onNavigate={() => setMobileOpen(false)} />
              <div className="mt-3 border-t border-line pt-3">
                <LogoutButton />
              </div>
            </div>
          ) : null}
        </header>

        <main className="mx-auto w-full max-w-6xl px-5 py-8 lg:px-8 lg:py-10">{children}</main>
      </div>
    </div>
  );
}
