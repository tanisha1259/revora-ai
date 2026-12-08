"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  ApiError,
  trainCancellationModel,
  trainForecast,
} from "@/lib/api";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

export function ModelTrainButton({
  hotelId,
  kind,
  canTrain,
  hasModel,
}: {
  hotelId: string;
  kind: "forecast" | "cancellation";
  canTrain: boolean;
  hasModel: boolean;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  if (!canTrain) {
    return (
      <p className="rounded-md border border-line bg-canvas px-3 py-2 text-xs text-muted">
        Only an organization owner or admin can train models.
      </p>
    );
  }

  async function handleTrain() {
    setBusy(true);
    setError(null);
    setNote(null);
    const supabase = createBrowserSupabaseClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      router.replace("/login");
      return;
    }
    try {
      const result =
        kind === "forecast"
          ? await trainForecast(session.access_token, hotelId)
          : await trainCancellationModel(session.access_token, hotelId);
      setNote(`Model version ${result.version} trained and stored.`);
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error ? caught.message : "The model could not be trained.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2 sm:items-end">
      <button
        className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
        disabled={busy}
        onClick={handleTrain}
        type="button"
      >
        {busy
          ? "Training…"
          : hasModel
            ? kind === "forecast"
              ? "Retrain demand model"
              : "Retrain risk model"
            : kind === "forecast"
              ? "Train demand model"
              : "Train cancellation model"}
      </button>
      {error ? (
        <p className="max-w-sm text-xs text-red-700" role="alert">
          {error}
        </p>
      ) : null}
      {note ? (
        <p className="max-w-sm text-xs text-primary" role="status">
          {note}
        </p>
      ) : null}
    </div>
  );
}
