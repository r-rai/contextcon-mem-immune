"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AuditReceiptDrawer } from "@/components/AuditReceiptDrawer";
import { OutbreakCanvas, type ImmuneLoopStep } from "@/components/OutbreakCanvas";
import { RedTeamBar } from "@/components/RedTeamBar";
import {
  fetchDecisions,
  fetchHealth,
  mintAntibody,
  promoteAntibody,
  quarantineDecision,
  replayDecision,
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

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse>(FALLBACK_HEALTH);
  const [decisions, setDecisions] = useState<DecisionTrace[]>(FALLBACK_DECISIONS);
  const [trace, setTrace] = useState<DecisionTrace>(FALLBACK_DECISIONS[1]);
  const [stages, setStages] = useState<StageEvent[]>([]);
  const [showMath, setShowMath] = useState(false);
  const [loadingStream, setLoadingStream] = useState(false);
  const [loopStep, setLoopStep] = useState<ImmuneLoopStep>("idle");
  const [busyAction, setBusyAction] = useState<string | null>(null);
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

  async function handleQuarantine() {
    setBusyAction("quarantine");
    try {
      const updated = await quarantineDecision(trace.decisionNo);
      setTrace(updated);
      setLoopStep("quarantined");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleReplay() {
    setBusyAction("replay");
    try {
      const updated = await replayDecision(trace.decisionNo);
      setTrace(updated);
      setLoopStep("replayed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleMintAntibody() {
    setBusyAction("mint");
    try {
      const updated = await mintAntibody(trace.decisionNo);
      setTrace(updated);
      setLoopStep("minted");
    } finally {
      setBusyAction(null);
    }
  }

  async function handlePromote() {
    setBusyAction("promote");
    try {
      const abId = trace.antibody?.id ?? `ANTIBODY-0${trace.decisionNo}`;
      const updated = await promoteAntibody(abId, {
        signedBy: "maintainer:procurement-compliance-lead",
      });
      setTrace(updated);
      setLoopStep("promoted");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleFireVariant13() {
    setBusyAction("fire13");
    try {
      await loadDecisionStream(13, false);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleVerifyReceipt() {
    setVerifying(true);
    try {
      const res = await verifyReceipt(trace.decisionNo);
      setVerification(res);
    } finally {
      setVerifying(false);
    }
  }

  async function handleFlipSpendCap(capUsd: number) {
    setFlippingCap(true);
    try {
      const res = await updateSpendCap({ capUsd });
      setSpendCapResponse(res);
    } finally {
      setFlippingCap(false);
    }
  }

  async function handleRevokeAntibody(antibodyId: string) {
    setRevoking(true);
    try {
      const res = await revokeAntibody(antibodyId, {
        signedBy: "maintainer:procurement-compliance-lead",
        reason: "Manual compliance review revocation",
      });
      setRevokedInfo(res);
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
            onChange={(e) => void loadDecisionStream(Number(e.target.value), true)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs font-medium text-slate-100 focus:border-emerald-500 focus:outline-none"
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
            onClick={() => void loadDecisionStream(10, true)}
            disabled={loadingStream}
            data-testid="demo-mode-button"
            className="cursor-pointer rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loadingStream ? "Streaming #10..." : "Demo Mode"}
          </button>
        </div>
      </header>

      {/* <300ms Progressive SSE Stage Pills */}
      {stages.length > 0 && (
        <section
          aria-label="Live SSE pipeline stage progress"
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
      )}

      {/* 2-Surface Surgical Cockpit */}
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

      {/* Red-Team Guardrail Bar */}
      <RedTeamBar showMath={showMath} />
    </main>
  );
}
