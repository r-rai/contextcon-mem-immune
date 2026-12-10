"use client";

import { useState } from "react";
import type { DecisionTrace, StageEvent } from "@/lib/contracts";

function formatUsd(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(amount);
}

function stagePillTone(status: StageEvent["status"]): string {
  switch (status) {
    case "ok":
      return "border-emerald-500/40 bg-emerald-950/60 text-emerald-200";
    case "fallback":
      return "border-amber-500/40 bg-amber-950/60 text-amber-200";
    case "blocked":
      return "border-rose-500/40 bg-rose-950/60 text-rose-200";
    case "error":
      return "border-red-500/50 bg-red-950/70 text-red-200";
    case "start":
    default:
      return "border-sky-500/40 bg-sky-950/60 text-sky-200";
  }
}

export function DemoConsole() {
  const [trace, setTrace] = useState<DecisionTrace | null>(null);
  const [stages, setStages] = useState<StageEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDemoMode() {
    const startedAt = performance.now();
    setLoading(true);
    setError(null);
    setStages([
      {
        stage: "recall",
        status: "start",
        message: "1/3 Recalling Decision #10 trace",
        elapsedMs: 0,
      },
      {
        stage: "blame",
        status: "start",
        message: "2/3 Computing WSMS causal blame",
        elapsedMs: 0,
      },
      {
        stage: "receipt",
        status: "start",
        message: "3/3 Loading quarantine & receipt chain",
        elapsedMs: 0,
      },
    ]);

    try {
      const response = await fetch("/api/decisions/10", {
        method: "GET",
        headers: { Accept: "application/json" },
        cache: "no-store",
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status} from /api/decisions/10`);
      }

      const data = (await response.json()) as DecisionTrace;
      const elapsedMs = Math.max(1, Math.round(performance.now() - startedAt));
      const finalStatus: StageEvent["status"] = data.fallbackUsed ? "fallback" : "ok";

      setTrace(data);
      setStages([
        {
          stage: "recall",
          status: finalStatus,
          message: `1/3 Trace loaded (${data.hops.length} hops)`,
          elapsedMs,
        },
        {
          stage: "blame",
          status: "ok",
          message: data.blame
            ? `2/3 Blame rank-1: ${data.blame.memoryId} (${data.blame.score})`
            : "2/3 Blame evaluated",
          elapsedMs,
        },
        {
          stage: "receipt",
          status: data.receipt.verified ? "ok" : "blocked",
          message: `3/3 Verdict ${data.verdict} -> ${data.verdictAfterHeal ?? data.verdict}`,
          elapsedMs,
        },
      ]);
    } catch (err) {
      const elapsedMs = Math.max(1, Math.round(performance.now() - startedAt));
      const message = err instanceof Error ? err.message : "Failed to fetch Decision #10";
      setError(message);
      setStages([
        {
          stage: "recall",
          status: "error",
          message: `Fetch failed: ${message}`,
          elapsedMs,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-6 sm:px-6">
      {/* Line-1 Hero Action Bar */}
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/80 px-5 py-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-semibold tracking-tight text-white">MEM-IMMUNE</h1>
            <span className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-xs font-medium text-slate-300">
              CP1 Walking Skeleton
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Governed Multi-Agent Memory Audit &amp; Causal Blame Console
          </p>
        </div>

        <div className="flex items-center gap-3">
          {trace && (
            <span
              data-testid="run-label-badge"
              className={
                trace.fallbackUsed
                  ? "rounded-full border border-amber-500/50 bg-amber-950/70 px-3 py-1 text-xs font-semibold text-amber-200"
                  : "rounded-full border border-emerald-500/50 bg-emerald-950/70 px-3 py-1 text-xs font-semibold text-emerald-200"
              }
            >
              {trace.fallbackUsed ? "Recorded Run" : "Live"}
            </span>
          )}
          <button
            type="button"
            onClick={handleDemoMode}
            disabled={loading}
            data-testid="demo-mode-button"
            className="cursor-pointer rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? "Loading Decision #10..." : "Demo Mode"}
          </button>
        </div>
      </header>

      {/* Immediate <300ms Progressive Stage Pills */}
      {stages.length > 0 && (
        <section
          aria-label="Pipeline stage progress"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3"
        >
          {stages.map((ev) => (
            <div
              key={`${ev.stage}-${ev.message}`}
              className={`flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${stagePillTone(ev.status)}`}
            >
              <span className="uppercase tracking-wide opacity-80">{ev.stage}</span>
              <span>{ev.message}</span>
              <span className="font-mono opacity-75">{ev.elapsedMs}ms</span>
            </div>
          ))}
        </section>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-500/40 bg-red-950/40 px-4 py-3 text-sm text-red-200"
        >
          Unable to load Decision #10 from backend API: <span className="font-mono">{error}</span>
        </div>
      )}

      {!trace && !error && (
        <section className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-6 py-10 text-center">
          <p className="text-sm text-slate-300">
            Click <strong className="text-emerald-300">Demo Mode</strong> above to load Decision #10
            and inspect the 4-hop outbreak trace, WSMS blame score, and verdict transition.
          </p>
        </section>
      )}

      {trace && (
        <div className="flex flex-col gap-6">
          {/* Vendor Header & Verdict Transition Strip */}
          <section className="grid gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 md:grid-cols-3">
            <div className="md:col-span-2">
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span className="font-mono font-semibold text-slate-200">{trace.decisionId}</span>
                <span>•</span>
                <span className="uppercase">{trace.phase}</span>
                <span>•</span>
                <span>{trace.latencyMs} ms total</span>
              </div>
              <h2 className="mt-1 text-lg font-semibold text-white">{trace.title}</h2>

              <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-xs text-slate-400">Vendor</dt>
                  <dd className="mt-1 font-medium text-slate-100">{trace.vendor.name}</dd>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-xs text-slate-400">Region</dt>
                  <dd className="mt-1 font-medium text-slate-100">{trace.vendor.region}</dd>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-xs text-slate-400">Tier</dt>
                  <dd className="mt-1 font-medium text-slate-100">Tier {trace.vendor.tier}</dd>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-xs text-slate-400">Amount</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-100">
                    {formatUsd(trace.amountUsd)}
                  </dd>
                </div>
              </dl>
            </div>

            {/* Verdict Transition Strip */}
            <div className="flex flex-col justify-between rounded-lg border border-slate-800 bg-slate-950/70 p-4">
              <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Verdict Transition
              </span>
              <div className="my-3 flex flex-wrap items-center gap-2">
                <span
                  data-testid="verdict-before"
                  className="rounded-md border border-rose-500/50 bg-rose-950/70 px-3 py-1.5 font-mono text-sm font-semibold text-rose-200"
                >
                  {trace.verdict}
                </span>
                <span className="text-slate-400" aria-hidden="true">
                  →
                </span>
                <span
                  data-testid="verdict-after"
                  className="rounded-md border border-emerald-500/50 bg-emerald-950/70 px-3 py-1.5 font-mono text-sm font-semibold text-emerald-200"
                >
                  {trace.verdictAfterHeal ?? trace.verdict}
                </span>
              </div>
              <div className="text-xs text-slate-400">
                Model: <span className="font-mono text-slate-300">{trace.tokenUsage.model}</span> •{" "}
                <span className="font-mono text-slate-300">
                  {trace.tokenUsage.input} in / {trace.tokenUsage.output} out
                </span>
              </div>
            </div>
          </section>

          {/* Blame Card */}
          {trace.blame && (
            <section
              aria-label="Causal Blame Analysis"
              className="rounded-xl border border-rose-500/40 bg-rose-950/20 p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className="text-xs font-semibold uppercase tracking-wider text-rose-300">
                    WSMS Rank-1 Blame
                  </span>
                  <span className="rounded border border-rose-500/40 bg-rose-950/80 px-2.5 py-0.5 font-mono text-xs text-rose-200">
                    {trace.blame.memoryId}
                  </span>
                </div>
                <span className="rounded-full border border-rose-500/50 bg-rose-950/80 px-3 py-1 font-mono text-xs font-semibold text-rose-100">
                  Score: {trace.blame.score}
                </span>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-slate-100">
                {trace.blame.plainEnglish}
              </p>
            </section>
          )}

          {/* All 4 Agent Hops */}
          <section aria-label="Agent Trace Hops" className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                Agent Execution Trace ({trace.hops.length} Hops)
              </h3>
              <span className="font-mono text-xs text-slate-400">
                Receipt: {trace.receipt.sha256.slice(0, 12)}... ({trace.receipt.verified ? "Verified" : "Unverified"})
              </span>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              {trace.hops.map((h) => (
                <article
                  key={`${h.conversationId}-${h.hop}`}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/80 p-4"
                >
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-300">
                          Hop {h.hop}
                        </span>
                        <span className="font-mono text-sm font-semibold text-white">{h.agent}</span>
                      </div>
                      <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-xs text-slate-300">
                        {h.datapack}
                      </span>
                    </div>

                    <p className="mt-3 text-sm font-medium text-slate-100">{h.action}</p>
                    <p className="mt-1 text-xs leading-relaxed text-slate-400">{h.reasoning}</p>
                  </div>

                  <div className="flex flex-col gap-2 border-t border-slate-800 pt-3 text-xs">
                    <div className="flex flex-wrap gap-4">
                      <div>
                        <span className="text-slate-400">Read: </span>
                        <span className="font-mono text-slate-200">
                          {h.memoryIdsRead.length > 0 ? h.memoryIdsRead.join(", ") : "none"}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400">Written: </span>
                        <span className="font-mono text-slate-200">
                          {h.memoryIdsWritten.length > 0 ? h.memoryIdsWritten.join(", ") : "none"}
                        </span>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center justify-between text-slate-400">
                      <span className="font-mono">Latency: {h.latencyMs} ms</span>
                      <span className="font-mono">
                        Tokens: {h.tokens.input} in / {h.tokens.output} out
                      </span>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
