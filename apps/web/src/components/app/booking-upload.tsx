"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { DownloadIcon, UploadIcon } from "@/components/icons";
import {
  API_BASE_URL,
  ApiError,
  downloadSyntheticSample,
  importBookings,
  importSyntheticSample,
  previewBookings,
  replaceSyntheticSample,
  type BookingImportSummary,
  type BookingPreviewSummary,
} from "@/lib/api";
import { formatDate, formatMoneyExact, formatNumber } from "@/lib/format";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

const MAX_BYTES = 5 * 1024 * 1024;

const statusStyles: Record<string, string> = {
  confirmed: "border-sky-200 bg-sky-50 text-sky-700",
  checked_in: "border-primary/20 bg-primary-soft text-primary",
  checked_out: "border-line bg-canvas text-muted",
  cancelled: "border-red-200 bg-red-50 text-red-700",
  no_show: "border-amber-200 bg-warning-soft text-warning",
};

function statusLabel(status: string) {
  return status.replace(/_/g, " ");
}

export function BookingUpload({
  hotelId,
  currency,
  canImport,
  hasSyntheticImport,
  canReplaceSynthetic,
}: {
  hotelId: string;
  currency: string;
  canImport: boolean;
  hasSyntheticImport: boolean;
  canReplaceSynthetic: boolean;
}) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<BookingPreviewSummary | null>(null);
  const [summary, setSummary] = useState<BookingImportSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);
  const [importing, setImporting] = useState(false);
  const [sampleLoading, setSampleLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [replacing, setReplacing] = useState(false);
  const [replaceOpen, setReplaceOpen] = useState(false);
  const [replaceText, setReplaceText] = useState("");
  const [replaceNote, setReplaceNote] = useState<string | null>(null);
  const [inputKey, setInputKey] = useState(0);

  function resetFile() {
    setFile(null);
    setPreview(null);
    setSummary(null);
    setError(null);
    setInputKey((key) => key + 1);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  }

  async function handleFile(selected: File | null) {
    setSummary(null);
    setError(null);
    setPreview(null);
    setFile(selected);
    if (!selected) {
      return;
    }
    if (selected.size > MAX_BYTES) {
      setError("Uploads are limited to 5 MB.");
      return;
    }
    if (!selected.name.toLowerCase().endsWith(".csv")) {
      setError("Choose a .csv file exported in the Revora template format.");
      return;
    }

    setValidating(true);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      setPreview(
        await previewBookings(session.access_token, hotelId, selected),
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error ? caught.message : "The file could not be validated.",
      );
    } finally {
      setValidating(false);
    }
  }

  async function handleImport() {
    if (!file || !preview) {
      return;
    }
    setImporting(true);
    setError(null);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      const result = await importBookings(session.access_token, hotelId, file);
      setSummary(result);
      setPreview(null);
      setFile(null);
      setInputKey((key) => key + 1);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(caught instanceof Error ? caught.message : "The import failed.");
    } finally {
      setImporting(false);
    }
  }

  async function handleSample() {
    const confirmed = window.confirm(
      "Import the labelled synthetic sample? It covers roughly two years of bookings and is marked as synthetic in import history.",
    );
    if (!confirmed) {
      return;
    }
    setSampleLoading(true);
    setError(null);
    setSummary(null);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      const result = await importSyntheticSample(session.access_token, hotelId);
      setSummary(result);
      resetFileInputOnly();
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error ? caught.message : "The sample could not be imported.",
      );
    } finally {
      setSampleLoading(false);
    }
  }

  async function handleReplaceSample() {
    if (replaceText !== "DELETE SYNTHETIC") {
      return;
    }
    setReplacing(true);
    setError(null);
    setReplaceNote(null);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      const result = await replaceSyntheticSample(
        session.access_token,
        hotelId,
        "DELETE SYNTHETIC",
      );
      setSummary(result.import_summary);
      setReplaceNote(
        `Replaced synthetic sample: ${formatNumber(
          result.deleted_bookings,
        )} synthetic bookings removed and ${formatNumber(
          result.import_summary.imported_count,
        )} imported. Uploaded bookings were not changed.`,
      );
      setReplaceOpen(false);
      setReplaceText("");
      resetFileInputOnly();
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error
          ? caught.message
          : "The synthetic sample could not be replaced.",
      );
    } finally {
      setReplacing(false);
    }
  }

  async function handleDownloadSample() {
    setDownloading(true);
    setError(null);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      const blob = await downloadSyntheticSample(session.access_token, hotelId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "revora-synthetic-bookings.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error ? caught.message : "The sample could not be downloaded.",
      );
    } finally {
      setDownloading(false);
    }
  }

  function resetFileInputOnly() {
    setFile(null);
    setPreview(null);
    setInputKey((key) => key + 1);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  }

  const busy = validating || importing || sampleLoading || downloading || replacing;
  const importable =
    Boolean(preview) &&
    preview !== null &&
    preview.invalid_count === 0 &&
    preview.valid_count > 0;

  return (
    <section className="rounded-lg border border-line bg-surface">
      <div className="flex flex-col gap-2 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-ink">Import bookings</h2>
          <p className="mt-1 text-xs text-muted">
            Canonical CSV only. Rows are validated before anything is committed.
          </p>
        </div>
        <a
          className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
          href={`${API_BASE_URL}/bookings/template.csv`}
        >
          <DownloadIcon className="h-3.5 w-3.5" />
          Download template
        </a>
      </div>

      <div className="space-y-5 px-5 py-5">
        {canImport ? (
          <>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <input
                accept=".csv,text/csv"
                className="block w-full max-w-md cursor-pointer rounded-md border border-line bg-canvas text-sm text-muted file:mr-3 file:border-0 file:border-r file:border-line file:bg-surface file:px-3 file:py-2.5 file:text-sm file:font-medium file:text-ink hover:file:bg-primary-soft"
                disabled={busy}
                key={inputKey}
                onChange={(event) => handleFile(event.target.files?.[0] ?? null)}
                ref={inputRef}
                type="file"
              />
              {file ? (
                <button
                  className="text-xs font-medium text-muted hover:text-ink"
                  disabled={busy}
                  onClick={resetFile}
                  type="button"
                >
                  Clear
                </button>
              ) : null}
            </div>
            <p className="text-xs text-muted">
              UTF-8 CSV, up to 50,000 rows and 5 MB. Required columns: booking_id, booking_date,
              arrival_date, departure_date, status, room_quantity, adr, market_segment,
              room_type, channel.
            </p>

            <div className="flex flex-wrap items-center gap-3">
              <button
                className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-60"
                disabled={busy}
                onClick={handleSample}
                type="button"
              >
                <UploadIcon className="h-3.5 w-3.5" />
                {sampleLoading ? "Importing sample…" : "Load synthetic sample"}
              </button>
              <button
                className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-muted transition hover:bg-canvas hover:text-ink disabled:cursor-not-allowed disabled:opacity-60"
                disabled={busy}
                onClick={handleDownloadSample}
                type="button"
              >
                <DownloadIcon className="h-3.5 w-3.5" />
                {downloading ? "Downloading…" : "Download sample CSV"}
              </button>
              <span className="text-xs text-muted">
                Two years of labelled synthetic stays. No guest PII is collected.
              </span>
            </div>
          </>
        ) : (
          <p className="rounded-md border border-line bg-canvas px-3 py-2 text-xs text-muted">
            Your role can view bookings but not import data. Ask an owner, admin, or analyst.
          </p>
        )}

        {hasSyntheticImport ? (
          <div className="rounded-md border border-amber-200 bg-warning-soft px-3.5 py-3 text-warning">
            <p className="text-xs font-semibold">Synthetic sample present</p>
            <p className="mt-1 text-xs leading-5">
              Replace it with a fresh sample matching this hotel&apos;s currency and
              capacity. Only synthetic-sample bookings are removed; uploaded bookings
              are never touched.
            </p>
            {canReplaceSynthetic ? (
              replaceOpen ? (
                <div className="mt-3 space-y-2">
                  <label
                    className="block text-[11px] font-medium"
                    htmlFor="replace-synthetic-confirm"
                  >
                    Type DELETE SYNTHETIC to confirm
                  </label>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      className="w-48 rounded-md border border-amber-300 bg-surface px-2.5 py-1.5 text-xs text-ink outline-none focus:border-primary"
                      disabled={busy}
                      id="replace-synthetic-confirm"
                      onChange={(event) => setReplaceText(event.target.value)}
                      placeholder="DELETE SYNTHETIC"
                      value={replaceText}
                    />
                    <button
                      className="rounded-md bg-warning px-3 py-1.5 text-xs font-semibold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                      disabled={busy || replaceText !== "DELETE SYNTHETIC"}
                      onClick={handleReplaceSample}
                      type="button"
                    >
                      {replacing ? "Replacing…" : "Replace sample"}
                    </button>
                    <button
                      className="rounded-md border border-amber-300 px-3 py-1.5 text-xs font-medium transition hover:bg-surface/60"
                      disabled={busy}
                      onClick={() => {
                        setReplaceOpen(false);
                        setReplaceText("");
                      }}
                      type="button"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  className="mt-2 rounded-md border border-amber-300 bg-surface/70 px-3 py-1.5 text-xs font-semibold transition hover:bg-surface disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={busy}
                  onClick={() => setReplaceOpen(true)}
                  type="button"
                >
                  Replace synthetic sample
                </button>
              )
            ) : (
              <p className="mt-2 text-[11px]">
                Only an owner or admin can replace the synthetic sample.
              </p>
            )}
          </div>
        ) : null}

        {validating ? (
          <p className="text-sm text-muted" role="status">
            Validating rows…
          </p>
        ) : null}

        {error ? (
          <p
            className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
            role="alert"
          >
            {error}
          </p>
        ) : null}

        {preview ? (
          <div className="space-y-4 rounded-md border border-line">
            <div className="grid grid-cols-2 gap-px bg-line sm:grid-cols-4">
              {[
                ["Rows", preview.row_count],
                ["New", preview.valid_count],
                ["Duplicates", preview.duplicate_count],
                ["Invalid", preview.invalid_count],
              ].map(([label, value]) => (
                <div className="bg-surface px-3 py-3" key={label}>
                  <p className="text-xs text-muted">{label}</p>
                  <p className="tabular mt-1 text-lg font-semibold text-ink">
                    {formatNumber(Number(value))}
                  </p>
                </div>
              ))}
            </div>

            <div className="px-4 pb-4">
              <p className="text-xs text-muted">
                {preview.filename} — {formatNumber(preview.row_count)} data row
                {preview.row_count === 1 ? "" : "s"} read. Existing booking IDs are
                skipped, not overwritten.
              </p>

              {preview.errors.length ? (
                <div className="mt-3 max-h-40 overflow-y-auto rounded border border-red-200 bg-red-50 px-3 py-2">
                  <p className="text-xs font-semibold text-red-700">
                    {formatNumber(preview.invalid_count)} row
                    {preview.invalid_count === 1 ? "" : "s"} need attention
                  </p>
                  <ul className="mt-1.5 space-y-1 text-xs text-red-700">
                    {preview.errors.slice(0, 20).map((item) => (
                      <li key={`${item.row}-${item.message}`}>
                        Row {item.row}: {item.message}
                      </li>
                    ))}
                  </ul>
                  {preview.invalid_count > 20 ? (
                    <p className="mt-1.5 text-xs text-red-700">
                      Showing the first 20 errors.
                    </p>
                  ) : null}
                </div>
              ) : null}

              {preview.sample.length ? (
                <div className="mt-3 overflow-x-auto rounded border border-line">
                  <table className="w-full min-w-[640px] text-left text-xs">
                    <thead className="bg-canvas uppercase tracking-wide text-muted">
                      <tr>
                        <th className="px-3 py-2 font-medium">Booking</th>
                        <th className="px-3 py-2 font-medium">Stay</th>
                        <th className="px-3 py-2 font-medium">Status</th>
                        <th className="px-3 py-2 text-right font-medium">Rooms</th>
                        <th className="px-3 py-2 text-right font-medium">ADR</th>
                        <th className="px-3 py-2 font-medium">Segment</th>
                        <th className="px-3 py-2 font-medium">Channel</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {preview.sample.map((row) => (
                        <tr key={row.external_booking_id}>
                          <td className="px-3 py-2 font-medium text-ink">
                            {row.external_booking_id}
                          </td>
                          <td className="px-3 py-2 text-muted">
                            {formatDate(row.arrival_date)} → {formatDate(row.departure_date)}
                          </td>
                          <td className="px-3 py-2">
                            <span
                              className={`inline-flex rounded-full border px-1.5 py-0.5 text-[10px] font-medium capitalize ${
                                statusStyles[row.status] ?? statusStyles.checked_out
                              }`}
                            >
                              {statusLabel(row.status)}
                            </span>
                          </td>
                          <td className="tabular px-3 py-2 text-right text-ink">
                            {row.room_quantity}
                          </td>
                          <td className="tabular px-3 py-2 text-right text-ink">
                            {formatMoneyExact(row.adr, currency)}
                          </td>
                          <td className="px-3 py-2 text-muted">{row.market_segment}</td>
                          <td className="px-3 py-2 text-muted">{row.channel}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}

              <div className="mt-4 flex flex-wrap items-center gap-3">
                <button
                  className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={!importable || busy}
                  onClick={handleImport}
                  type="button"
                >
                  {importing
                    ? "Importing…"
                    : `Import ${formatNumber(preview.valid_count)} booking${
                        preview.valid_count === 1 ? "" : "s"
                      }`}
                </button>
                {!importable && preview.invalid_count > 0 ? (
                  <span className="text-xs text-muted">
                    Fix every invalid row before importing. Nothing has been saved.
                  </span>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        {replaceNote ? (
          <p className="rounded-md border border-primary/20 bg-primary-soft px-3 py-2 text-xs text-primary">
            {replaceNote}
          </p>
        ) : null}

        {summary ? (
          <div className="rounded-md border border-primary/20 bg-primary-soft px-4 py-3 text-sm text-primary">
            <p className="font-semibold">
              Imported {formatNumber(summary.imported_count)} booking
              {summary.imported_count === 1 ? "" : "s"} from {summary.filename}
            </p>
            <p className="mt-1 text-xs">
              {formatNumber(summary.row_count)} row
              {summary.row_count === 1 ? "" : "s"} read ·{" "}
              {formatNumber(summary.duplicate_count)} duplicate
              {summary.duplicate_count === 1 ? "" : "s"} skipped ·{" "}
              {summary.data_label === "synthetic" ? "synthetic sample" : "uploaded data"}
            </p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
