export function DataProvenance({ labels }: { labels?: string[] }) {
  const sourceLabels = labels ?? [];
  const synthetic = sourceLabels.includes("synthetic");
  const uploaded = sourceLabels.includes("uploaded");
  if (!synthetic && !uploaded) {
    return null;
  }

  const mixed = synthetic && uploaded;
  const title = mixed
    ? "Mixed dataset"
    : synthetic
      ? "Synthetic sample data"
      : "Uploaded booking data";
  const body = mixed
    ? "Figures combine labelled synthetic rows with uploaded bookings. Do not treat them as live hotel performance."
    : synthetic
      ? "Figures come from the labelled synthetic sample. They are useful for testing, not live performance."
      : "Figures come from imported booking files for this property.";

  return (
    <section
      aria-label="Data provenance"
      className={`flex flex-col gap-2 rounded-lg border px-4 py-3 text-xs sm:flex-row sm:items-center sm:justify-between ${
        synthetic
          ? "border-amber-200 bg-warning-soft text-warning"
          : "border-line bg-surface text-muted"
      }`}
    >
      <span className="flex items-center gap-2">
        <span
          className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
            synthetic
              ? "border-amber-300 bg-surface/70"
              : "border-line bg-canvas"
          }`}
        >
          {mixed ? "Mixed" : synthetic ? "Synthetic" : "Uploaded"}
        </span>
        <span className="font-semibold">{title}</span>
      </span>
      <span className="leading-5">{body}</span>
    </section>
  );
}
