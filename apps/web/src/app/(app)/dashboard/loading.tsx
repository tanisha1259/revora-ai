export default function DashboardLoading() {
  return (
    <div className="space-y-8" aria-busy="true" aria-live="polite">
      <div className="h-20 animate-pulse rounded-lg border border-line bg-surface" />
      <div className="h-28 animate-pulse rounded-lg border border-line bg-surface" />
      <div className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="h-64 animate-pulse rounded-lg border border-line bg-surface" />
        <div className="h-64 animate-pulse rounded-lg border border-line bg-surface" />
      </div>
      <span className="sr-only">Loading workspace</span>
    </div>
  );
}
