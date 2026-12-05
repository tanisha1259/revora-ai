"use client";

import { useCallback, useEffect, useState } from "react";

import { API_BASE_URL, fetchApiHealth } from "@/lib/api";

type ConnectionState = "checking" | "online" | "offline";

export function ApiStatus() {
  const [state, setState] = useState<ConnectionState>("checking");
  const [version, setVersion] = useState<string | null>(null);

  const checkConnection = useCallback(async () => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5000);

    try {
      const health = await fetchApiHealth(controller.signal);
      setVersion(health.version);
      setState("online");
    } catch {
      setState("offline");
    } finally {
      window.clearTimeout(timeout);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5000);

    fetchApiHealth(controller.signal)
      .then((health) => {
        if (!active) {
          return;
        }
        setVersion(health.version);
        setState("online");
      })
      .catch(() => {
        if (active) {
          setState("offline");
        }
      })
      .finally(() => {
        window.clearTimeout(timeout);
      });

    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, []);

  const label =
    state === "online"
      ? "API connected"
      : state === "offline"
        ? "API unavailable"
        : "Checking API";

  return (
    <div className="rounded-2xl border border-white/10 bg-slate-900/60 p-4 backdrop-blur">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="relative flex h-2.5 w-2.5">
            {state === "online" ? (
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
            ) : null}
            <span
              className={`relative inline-flex h-2.5 w-2.5 rounded-full ${
                state === "online"
                  ? "bg-emerald-400"
                  : state === "offline"
                    ? "bg-rose-400"
                    : "bg-amber-300"
              }`}
            />
          </span>
          <div>
            <p className="text-sm font-medium text-white" aria-live="polite">
              {label}
            </p>
            <p className="text-xs text-slate-400">
              {state === "online"
                ? `Revora API v${version ?? "0.1.0"}`
                : state === "offline"
                  ? "Start the FastAPI service to connect."
                  : "Contacting the configured API base URL."}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => {
            setState("checking");
            setVersion(null);
            void checkConnection();
          }}
          className="rounded-lg border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-white/20 hover:bg-white/5 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
        >
          Retry
        </button>
      </div>
      <p className="mt-3 truncate text-[11px] text-slate-500" title={API_BASE_URL}>
        {API_BASE_URL}
      </p>
    </div>
  );
}
