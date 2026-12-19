"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AuditReceiptDrawer } from "@/components/AuditReceiptDrawer";
import { OutbreakCanvas } from "@/components/OutbreakCanvas";
import { PolicyGovernancePanel } from "@/components/PolicyGovernancePanel";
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
import { stagePillTone } from "@/lib/format";
import type { CockpitMode } from "@/lib/immuneLoop";

const INITIAL_DECISION_10 =
  FALLBACK_DECISIONS.find((d) => d.decisionNo === 10) ?? FALLBACK_DECISIONS[0];

const COCKPIT_MODES: { id: CockpitMode; label: string }[] = [
  { id: "audit", label: "Audit Review" },
  { id: "governance", label: "Policy & Governance" },
  { id: "redteam", label: "Red-Team Lab" },
];

export default function HomePage() {
  const [activeMode, setActiveMode] = useState<CockpitMode>("audit");
  const [health, setHealth] = useState<HealthResponse>(FALLBACK_HEALTH);
  const [decisions, setDecisions] = useState<DecisionTrace[]>(FALLBACK_DECISIONS);
  const [trace, setTrace] = useState<DecisionTrace>(INITIAL_DECISION_10);
  const [stages, setStages] = useState<StageEvent[]>([]);
  const [stagesExpanded, setStagesExpanded] = useState(false);
  const [showMath, setShowMath] = useState(false);
  const [loadingStream, setLoadingStream] = useState(false);
  const [streamingDecisionNo, setStreamingDecisionNo] = useState<number | null>(null);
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

  const syncDecisionInList = useCallback((updated: DecisionTrace) => {
    setDecisions((prev) =>
      prev.map((d) => (d.decisionNo === updated.decisionNo ? updated : d)),
    );
  }, []);

  const loadDecisionStream = useCallback(async (decisionNo: number) => {
    streamAbortRef.current?.abort();
    const controller = new AbortController();
    streamAbortRef.current = controller;

    setLoadingStream(true);
    setStreamingDecisionNo(decisionNo);
    setActionError(null);
    setNotFoundMessage(null);
    setVerification(null);
    setSpendCapResponse(null);
    setRevokedInfo(null);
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
        syncDecisionInList(streamed);
        setLoadingStream(false);
        setStreamingDecisionNo(null);
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        const msg = err instanceof ApiError ? err.detail : `Decision #${decisionNo} not found`;
        setNotFoundMessage(msg);
        setStages([]);
        setLoadingStream(false);
        setStreamingDecisionNo(null);
      }
    }
  }, [syncDecisionInList]);

  useEffect(() => {
    let active = true;
    void fetchHealth().then((h) => {
      if (active) setHealth(h);
    });
    void fetchDecisions().then((res) => {
      if (active && res.decisions.length > 0) setDecisions(res.decisions);
    });
    void loadDecisionStream(10);
    return () => {
      active = false;
      streamAbortRef.current?.abort();
    };
  }, [loadDecisionStream]);

  async function handleDemoReset() {
    setBusyAction("reset");
    setStreamingDecisionNo(10);
    setActionError(null);
    setNotFoundMessage(null);
    try {
      const h = await resetDemoSession();
      setHealth(h);
      const res = await fetchDecisions();
      if (res.decisions.length > 0) setDecisions(res.decisions);
      await loadDecisionStream(10);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Failed to reset demo session");
      setStreamingDecisionNo(null);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleQuarantine() {
    if (!trace.blame) {
      setActionError("No culprit memory to quarantine on this decision.");
      return;
    }
    setBusyAction("quarantine");
    setActionError(null);
    try {
      const updated = await quarantineDecision(trace.decisionNo);
      setTrace(updated);
      syncDecisionInList(updated);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Quarantine failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleReplay() {
    if (!trace.quarantine) {
      setActionError("Quarantine the culprit memory before replaying.");
      return;
    }
    setBusyAction("replay");
    setActionError(null);
    try {
      const updated = await replayDecision(trace.decisionNo);
      setTrace(updated);
      syncDecisionInList(updated);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Replay failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleMintAntibody() {
    if (!trace.quarantine) {
      setActionError("Quarantine the culprit memory before minting an antibody.");
      return;
    }
    setBusyAction("mint");
    setActionError(null);
    try {
      const updated = await mintAntibody(trace.decisionNo);
      setTrace(updated);
      syncDecisionInList(updated);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Antibody mint failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handlePromote() {
    if (!trace.antibody) {
      setActionError("Mint an antibody before approving and promoting.");
      return;
    }
    setBusyAction("promote");
    setActionError(null);
    try {
      const updated = await promoteAntibody(trace.antibody.id, {
        signedBy: "maintainer:procurement-compliance-lead",
      });
      setTrace(updated);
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
      await loadDecisionStream(13);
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
      if (listRes.decisions.length > 0) {
        setDecisions(listRes.decisions);
        const refreshedCurrent = listRes.decisions.find((d) => d.decisionNo === trace.decisionNo);
        if (refreshedCurrent) {
          setTrace(refreshedCurrent);
        }
      } else if (trace.antibody?.id === antibodyId) {
        setTrace((prev) =>
          prev.antibody ? { ...prev, antibody: { ...prev.antibody, revoked: true } } : prev,
        );
      }
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : "Antibody revocation failed");
    } finally {
      setRevoking(false);
    }
  }

  const latestStage = stages[stages.length - 1];
  const hasBlockedStage = stages.some((ev) => ev.status === "blocked" || ev.status === "error");
  const activeStreamNo = streamingDecisionNo ?? 10;

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-5 overflow-x-hidden px-4 py-5 sm:px-6">
      {/* Top Bar */}
      <header className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/90 px-4 py-3.5 sm:px-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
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
              <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                Policy Store: {health.db === "up" ? "Connected" : "Offline"} • {health.mekoMode}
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
              onChange={(e) => void loadDecisionStream(Number(e.target.value))}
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
              {loadingStream || busyAction === "reset" ? `Streaming #${activeStreamNo}...` : "Demo Mode"}
            </button>
          </div>
        </div>

        {/* Three-Mode Task Switcher & Compact SSE Status Badge */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/90 pt-3">
          <div
            role="tablist"
            aria-label="Cockpit task modes"
            data-testid="cockpit-mode-switcher"
            className="inline-flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/80 p-1"
          >
            {COCKPIT_MODES.map((mode) => {
              const selected = activeMode === mode.id;
              return (
                <button
                  key={mode.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  data-testid={`mode-${mode.id}`}
                  onClick={() => setActiveMode(mode.id)}
                  className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                    selected
                      ? "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-500/50"
                      : "text-slate-400 hover:bg-slate-800/80 hover:text-slate-100"
                  }`}
                >
                  {mode.label}
                </button>
              );
            })}
          </div>

          {stages.length > 0 && (
            <button
              type="button"
              aria-expanded={stagesExpanded}
              data-testid="sse-stage-toggle"
              onClick={() => setStagesExpanded((v) => !v)}
              className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1 text-[11px] font-medium transition ${
                loadingStream
                  ? "border-sky-500/40 bg-sky-950/60 text-sky-200 hover:bg-sky-900/60"
                  : hasBlockedStage
                    ? "border-amber-500/40 bg-amber-950/50 text-amber-200 hover:bg-amber-900/50"
                    : "border-emerald-500/40 bg-emerald-950/50 text-emerald-200 hover:bg-emerald-900/50"
              }`}
            >
              <span>
                {loadingStream
                  ? `Streaming #${activeStreamNo} (${stages.length} stages)`
                  : `Pipeline: ${stages.length} stages • ${latestStage?.elapsedMs ?? 0}ms`}
              </span>
              <span className="text-[10px] opacity-80">{stagesExpanded ? "▲ Hide" : "▼ Inspect"}</span>
            </button>
          )}
        </div>

        {/* Expandable SSE Stage Pills */}
        {stagesExpanded && stages.length > 0 && (
          <section
            aria-label="Live SSE pipeline stage progress"
            data-testid="sse-stage-list"
            className="flex flex-wrap items-center gap-1.5 border-t border-slate-800/80 pt-2.5"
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
        )}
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

      {/* Mode 1: Audit Review (default, read-only policy state) */}
      {activeMode === "audit" &&
        (notFoundMessage ? (
          <section
            data-testid="decision-not-found"
            className="flex flex-col items-start gap-3 rounded-xl border border-amber-500/40 bg-amber-950/30 p-5 text-sm text-amber-100"
          >
            <h2 className="font-semibold text-white">Decision Not Found</h2>
            <p className="text-xs text-amber-200">{notFoundMessage}</p>
            <button
              type="button"
              onClick={() => void loadDecisionStream(10)}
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
              />
            </div>
          </div>
        ))}

      {/* Mode 2: Policy & Governance */}
      {activeMode === "governance" && (
        <PolicyGovernancePanel
          trace={trace}
          decisions={decisions}
          showMath={showMath}
          spendCapResponse={spendCapResponse}
          flippingCap={flippingCap}
          onFlipSpendCap={(cap) => void handleFlipSpendCap(cap)}
          revoking={revoking}
          revokedInfo={revokedInfo}
          onRevokeAntibody={(id) => void handleRevokeAntibody(id)}
        />
      )}

      {/* Mode 3: Red-Team Lab */}
      {activeMode === "redteam" && <RedTeamBar showMath={showMath} />}
    </main>
  );
}
