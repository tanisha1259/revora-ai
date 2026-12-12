"use client";

export default function DashboardError({ reset }: { reset: () => void }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-6">
      <h1 className="text-lg font-semibold text-ink">This view could not be loaded</h1>
      <p className="mt-2 text-sm leading-6 text-muted">
        The API request failed. It may be starting after a period of inactivity.
        Try again in a moment.
      </p>
      <button
        className="mt-5 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover"
        onClick={reset}
        type="button"
      >
        Try again
      </button>
    </div>
  );
}
