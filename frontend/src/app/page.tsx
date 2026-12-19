"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AuditReceiptDrawer } from "@/components/AuditReceiptDrawer";
import { OutbreakCanvas, type ImmuneLoopStep } from "@/components/OutbreakCanvas";
import { RedTeamBar } from "@/components/RedTeamBar";
import {
  ApiError,
  fetchDecisions,
  fetchHealth,
  mintAntibody,
  promoteAntibody,
  quarantineDecision,
  replayDecision,
  resetDemoSession,
  revokeAntibody,
  streamDecision,
  updateSpendCap,
  verifyReceipt,
} from "@/lib/api";
import type {
  DecisionTrace,
  HealthResponse,
  ReceiptVerifyResponse,
  RevokeResponse,
  SpendCapResponse,
  StageEvent,
} from "@/lib/contracts";
import { FALLBACK_DECISIONS, FALLBACK_HEALTH } from "@/lib/fallback";
import { buildPlainStageSummary, formatMekoMode, stagePillTone } from "@/lib/format";

const INITIAL_DECISION_10 =
  FALLBACK_DECISIONS.find((d) => d.decisionNo === 10) ?? FALLBACK_DECISIONS[0];

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse>(FALLBACK_HEALTH);
  const [decisions, setDecisions] = useState<DecisionTrace[]>(FALLBACK_DECISIONS);
  const [trace, setTrace] = useState<DecisionTrace>(INITIAL_DECISION_10);
  const [stages, setStages] = useState<StageEvent[]>([]);
  const [showMath, setShowMath] = useState(false);
  const [loadingStream, setLoadingStream] = useState(false);
  const [loopStep, setLoopStep] = useState<ImmuneLoopStep>("idle");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notFoundMessage, setNotFoundMessage] = useState<string | null>(null);
  const [verification, setVerification] = useState<ReceiptVerifyResponse | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [spendCapResponse, setSpendCapResponse] = useState<SpendCapResponse | null>(null);
  const [flippingCap, setFlippingCap] = useState(false);
  const [revoking, setRevoking] = useState(false);
  const [revokedInfo, setRevokedInfo] = useState<RevokeResponse | null>(null);
  const streamAbortRef = useRef<AbortController | null>(null);

  const loadDecisionStream = useCallback(async (decisionNo: number, resetLoop = true) => {
    streamAbortRef.current?.abort();
    const controller = new AbortController();
    streamAbortRef.current = controller;

    setLoadingStream(true);
    setActionError(null);
    setNotFoundMessage(null);
    setVerification(null);
    setSpendCapResponse(null);
    setRevokedInfo(null);
    if (resetLoop) setLoopStep("idle");
    setStages([
      {
        stage: "recall",
        status: "start",
        message: `Streaming decision #${decisionNo} trace`,
        elapsedMs: 0,
      },
    ]);

    try {
      const streamed = await streamDecision(
        decisionNo,
        (ev) => {
          if (controller.signal.aborted) return;
          setStages((prev) => {
            const withoutInit = prev.filter((item) => item.message !== `Streaming decision #${decisionNo} trace`);
            return [...withoutInit, ev];
          });
        },
        controller.signal,
      );

      if (!controller.signal.aborted) {
        setTrace(streamed);
        setLoadingStream(false);
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        const msg = err instanceof ApiError ? err.detail : `Decision #${decisionNo} not found`;
        setNotFoundMessage(msg);
        setStages([]);
        setLoadingStream(false);
      }
    }
  }, []);

  useEffect(() => {
    let active = true;
    void fetchHealth().then((h) => {
      if (active) setHealth(h);
    });
    void fetchDecisions().then((res) => {
      if (active && res.decisions.length > 0) setDecisions(res.decisions);
    });
    void loadDecisionStream(10, true);
    return () => {
      active = false;
      streamAbortRef.current?.abort();
    };
  }, [loadDecisionStream]);

  async function handleDemoReset() {
    setBusyAction("reset");
    setActionError(null);
    setNotFoundMessage(null);
    try {
      const h = await resetDemoSession();
      setHealth(h);
      const res = await fetchDecisions();
      if (res.decisions.length > 0) setDecisions(res.decisions);
      await loadDecisionStream(10, true);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Failed to reset demo session");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleQuarantine() {
    setBusyAction("quarantine");
    setActionError(null);
    try {
      const updated = await quarantineDecision(trace.decisionNo);
      setTrace(updated);
      setLoopStep("quarantined");
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Quarantine failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleReplay() {
    setBusyAction("replay");
    setActionError(null);
    try {
      const updated = await replayDecision(trace.decisionNo);
      setTrace(updated);
      setLoopStep("replayed");
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Replay failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleMintAntibody() {
    setBusyAction("mint");
    setActionError(null);
    try {
      const updated = await mintAntibody(trace.decisionNo);
      setTrace(updated);
      setLoopStep("minted");
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Antibody mint failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handlePromote() {
    setBusyAction("promote");
    setActionError(null);
    try {
      const abId = trace.antibody?.id ?? `ANTIBODY-0${trace.decisionNo}`;
      const updated = await promoteAntibody(abId, {
        signedBy: "maintainer:procurement-compliance-lead",
      });
      setTrace(updated);
      setLoopStep("promoted");
      const listRes = await fetchDecisions();
      if (listRes.decisions.length > 0) setDecisions(listRes.decisions);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Antibody promotion failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleFireVariant13() {
    setBusyAction("fire13");
    setActionError(null);
    try {
      await loadDecisionStream(13, false);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleVerifyReceipt() {
    setVerifying(true);
    setActionError(null);
    try {
      const res = await verifyReceipt(trace.decisionNo);
      setVerification(res);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Receipt verification failed");
    } finally {
      setVerifying(false);
    }
  }

  async function handleFlipSpendCap(capUsd: number) {
    setFlippingCap(true);
    setActionError(null);
    try {
      const res = await updateSpendCap({ capUsd });
      setSpendCapResponse(res);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Spend-cap update failed");
    } finally {
      setFlippingCap(false);
    }
  }

  async function handleRevokeAntibody(antibodyId: string) {
    setRevoking(true);
    setActionError(null);
    try {
      const res = await revokeAntibody(antibodyId, {
        signedBy: "maintainer:procurement-compliance-lead",
        reason: "Manual compliance review revocation",
      });
      setRevokedInfo(res);
      const listRes = await fetchDecisions();
      if (listRes.decisions.length > 0) setDecisions(listRes.decisions);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Antibody revocation failed");
    } finally {
      setRevoking(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-5 overflow-x-hidden px-4 py-5 sm:px-6">
      {/* Top Bar */}
      <header className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/90 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-5">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-lg font-bold tracking-tight text-white sm:text-xl">MEM-IMMUNE</h1>
            <span
              data-testid="run-label-badge"
              className={
                trace.fallbackUsed
                  ? "rounded-full border border-amber-500/50 bg-amber-950/70 px-2.5 py-0.5 text-xs font-semibold text-amber-200"
                  : "rounded-full border border-emerald-500/50 bg-emerald-950/70 px-2.5 py-0.5 text-xs font-semibold text-emerald-200"
              }
            >
              {trace.fallbackUsed ? "Recorded Run" : "Live"}
            </span>
            <span
              data-testid="runtime-status-badge"
              className={`rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300 ${
                showMath ? "font-mono" : ""
              }`}
            >
              Policy Store: {health.db === "up" ? "Connected" : "Offline"} •{" "}
              {formatMekoMode(health.mekoMode, showMath)}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Deterministic Memory Immune System &amp; Shared Antibody Vaccination
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="decision-selector">
            Select decision
          </label>
          <select
            id="decision-selector"
            data-testid="decision-selector"
            value={trace.decisionNo}
            onChange={(e) => void loadDecisionStream(Number(e.target.value), true)}
            className="w-full max-w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs font-medium text-slate-100 focus:border-emerald-500 focus:outline-none sm:w-auto"
          >
            {decisions.map((d) => (
              <option key={d.decisionNo} value={d.decisionNo}>
                #{d.decisionNo} • {d.vendor.name} ({d.phase})
              </option>
            ))}
          </select>

          <button
            type="button"
            aria-pressed={showMath}
            onClick={() => setShowMath((v) => !v)}
            data-testid="show-math-toggle"
            className={`cursor-pointer rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
              showMath
                ? "border-sky-500/60 bg-sky-950/80 text-sky-200"
                : "border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700"
            }`}
          >
            {showMath ? "Hide Math" : "Show Math"}
          </button>

          <button
            type="button"
            onClick={() => void handleDemoReset()}
            disabled={loadingStream || busyAction !== null}
            data-testid="demo-mode-button"
            className="cursor-pointer rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loadingStream || busyAction === "reset" ? "Streaming #10..." : "Demo Mode"}
          </button>
        </div>
      </header>

      {actionError && (
        <div
          role="alert"
          data-testid="action-error-banner"
          className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/50 bg-rose-950/60 px-4 py-2.5 text-xs text-rose-100"
        >
          <span>{actionError}</span>
          <button
            type="button"
            onClick={() => setActionError(null)}
            className="cursor-pointer rounded border border-rose-400/40 px-2 py-0.5 text-[11px] hover:bg-rose-900/50"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* <300ms Progressive SSE Stage Progress */}
      {stages.length > 0 &&
        (showMath ? (
          <section
            aria-label="Live SSE pipeline stage progress"
            data-testid="stage-pills-technical"
            className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5"
          >
            {stages.map((ev, idx) => (
              <div
                key={`${ev.stage}-${idx}`}
                className={`flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${stagePillTone(ev.status)}`}
              >
                <span className="uppercase tracking-wide opacity-80">{ev.stage}</span>
                <span className="truncate">{ev.message}</span>
                <span className="font-mono opacity-75">{ev.elapsedMs}ms</span>
              </div>
            ))}
          </section>
        ) : (
          (() => {
            const summary = buildPlainStageSummary(stages, trace, loadingStream);
            return (
              <section
                aria-label="Compliance audit progress summary"
                data-testid="stage-summary-plain"
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${stagePillTone(summary.status)}`}
                  >
                    {summary.headline}
                  </span>
                  <span className="text-slate-300">{summary.detail}</span>
                </div>
                <span className="text-[11px] text-slate-400">
                  Enable &ldquo;Show Math&rdquo; for stage-by-stage technical telemetry
                </span>
              </section>
            );
          })()
        ))}

      {/* 2-Surface Surgical Cockpit */}
      {notFoundMessage ? (
        <section
          data-testid="decision-not-found"
          className="flex flex-col items-start gap-3 rounded-xl border border-amber-500/40 bg-amber-950/30 p-5 text-sm text-amber-100"
        >
          <h2 className="font-semibold text-white">Decision Not Found</h2>
          <p className="text-xs text-amber-200">{notFoundMessage}</p>
          <button
            type="button"
            onClick={() => void loadDecisionStream(10, true)}
            className="cursor-pointer rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
          >
            Return to Decision #10
          </button>
        </section>
      ) : (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="min-w-0 lg:col-span-7">
            <OutbreakCanvas
              trace={trace}
              showMath={showMath}
              loopStep={loopStep}
              busyAction={busyAction}
              onQuarantine={() => void handleQuarantine()}
              onReplay={() => void handleReplay()}
              onMintAntibody={() => void handleMintAntibody()}
              onPromote={() => void handlePromote()}
              onFireVariant13={() => void handleFireVariant13()}
            />
          </div>
          <div className="min-w-0 lg:col-span-5">
            <AuditReceiptDrawer
              trace={trace}
              showMath={showMath}
              verification={verification}
              verifying={verifying}
              onVerifyReceipt={() => void handleVerifyReceipt()}
              spendCapResponse={spendCapResponse}
              flippingCap={flippingCap}
              onFlipSpendCap={(cap) => void handleFlipSpendCap(cap)}
              revoking={revoking}
              revokedInfo={revokedInfo}
              onRevokeAntibody={(id) => void handleRevokeAntibody(id)}
            />
          </div>
        </div>
      )}

      {/* Red-Team Guardrail Bar */}
      <RedTeamBar showMath={showMath} />
    </main>
  );
}
