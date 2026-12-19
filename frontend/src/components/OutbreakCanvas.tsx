"use client";

import type { DecisionTrace } from "@/lib/contracts";
import { AGENT_LABELS, AGENT_ORDER, formatUsd, getBlameSummary, verdictTone } from "@/lib/format";

export type ImmuneLoopStep = "idle" | "quarantined" | "replayed" | "minted" | "promoted";

interface OutbreakCanvasProps {
  trace: DecisionTrace;
  showMath: boolean;
  loopStep: ImmuneLoopStep;
  busyAction: string | null;
  onQuarantine: () => void;
  onReplay: () => void;
  onMintAntibody: () => void;
  onPromote: () => void;
  onFireVariant13: () => void;
}

const TRACK_Y = [78, 118, 158, 198];
const HOP_X = [170, 330, 490, 650];

export function OutbreakCanvas({
  trace,
  showMath,
  loopStep,
  busyAction,
  onQuarantine,
  onReplay,
  onMintAntibody,
  onPromote,
  onFireVariant13,
}: OutbreakCanvasProps) {
  const isOutbreak =
    trace.phase === "outbreak" || (trace.verdict === "APPROVED" && !trace.vendor.soc2);
  const healedVerdict =
    loopStep === "promoted" || loopStep === "replayed"
      ? (trace.verdictAfterHeal ?? "BLOCKED")
      : trace.verdictAfterHeal;
  const blockedAtHop1 =
    (trace.verdict === "BLOCKED" && trace.hops.length <= 1) ||
    loopStep === "promoted" ||
    loopStep === "replayed";
  const hopMap = new Map(trace.hops.map((h) => [h.agent, h]));

  const loopButtons = [
    { id: "quarantine", label: "1. Quarantine", done: loopStep !== "idle", onClick: onQuarantine },
    {
      id: "replay",
      label: "2. Replay",
      done: loopStep === "replayed" || loopStep === "minted" || loopStep === "promoted",
      onClick: onReplay,
    },
    {
      id: "mint",
      label: "3. Mint Antibody",
      done: loopStep === "minted" || loopStep === "promoted",
      onClick: onMintAntibody,
    },
    {
      id: "promote",
      label: "4. Approve & Promote",
      done: loopStep === "promoted",
      onClick: onPromote,
    },
    {
      id: "fire13",
      label: "5. Fire #13",
      done: trace.decisionNo === 13 && trace.verdict === "BLOCKED",
      onClick: onFireVariant13,
      accent: true,
    },
  ];

  return (
    <section
      aria-label="Outbreak SpreadLine Canvas"
      className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-5"
    >
      {/* Header & Red-to-Green Verdict Strip */}
      <div className="flex flex-col gap-3 border-b border-slate-800 pb-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="font-mono font-semibold text-slate-200">{trace.decisionId}</span>
            <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 uppercase text-slate-300">
              {trace.phase}
            </span>
            <span>
              {trace.vendor.region} • Tier {trace.vendor.tier}
            </span>
            <span className="font-mono font-semibold text-slate-200">
              {formatUsd(trace.amountUsd)}
            </span>
          </div>
          <h2 className="mt-1.5 text-base font-semibold text-white sm:text-lg">{trace.title}</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Vendor: <span className="text-slate-200">{trace.vendor.name}</span> •{" "}
            {trace.vendor.soc2 ? "SOC2 Type II verified" : "No SOC2 report on file"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Verdict
          </span>
          <span
            data-testid="verdict-before"
            className={`rounded-md border px-2.5 py-1 font-mono text-xs font-semibold ${
              isOutbreak || (trace.phase === "variant" && trace.verdict === "BLOCKED")
                ? "border-rose-500/60 bg-rose-950/80 text-rose-200"
                : verdictTone(trace.verdict)
            }`}
          >
            {trace.phase === "variant" && trace.verdict === "BLOCKED"
              ? `APPROVED (${formatUsd(trace.amountUsd)} RISK)`
              : `${trace.verdict}${isOutbreak ? ` (${formatUsd(trace.amountUsd)} RISK)` : ""}`}
          </span>
          {(healedVerdict || (trace.phase === "variant" && trace.verdict === "BLOCKED")) && (
            <>
              <span className="text-slate-500" aria-hidden="true">
                →
              </span>
              <span
                data-testid="verdict-after"
                className="rounded-md border border-emerald-500/60 bg-emerald-950/80 px-2.5 py-1 font-mono text-xs font-semibold text-emerald-200"
              >
                {healedVerdict ?? "BLOCKED"}
                {trace.antibody?.promotedAt ||
                loopStep === "promoted" ||
                (trace.phase === "variant" && trace.verdict === "BLOCKED")
                  ? ` + ${trace.antibody?.id ?? "ANTIBODY-010"} PROMOTED`
                  : ""}
              </span>
            </>
          )}
        </div>
      </div>

      {/* Pure Inline SVG SpreadLine Ego Rail */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-medium text-slate-300">
            Memory SpreadLine Across 4 Procurement Agents
          </span>
          <span className="text-slate-400">
            {blockedAtHop1
              ? "Antibody barrier active at Hop 1"
              : isOutbreak
                ? "Sleeper memory propagated across 4 hops"
                : "Clean baseline execution"}
          </span>
        </div>
        <svg
          viewBox="0 0 760 226"
          role="img"
          aria-label="SpreadLine ego rail showing patient-zero memory propagation and Hop 1 antibody block"
          className="h-auto w-full select-none"
        >
          <line
            x1="120"
            y1="32"
            x2="720"
            y2="32"
            stroke={blockedAtHop1 ? "#10b981" : isOutbreak ? "#f43f5e" : "#475569"}
            strokeWidth="2.5"
            strokeDasharray={isOutbreak && !blockedAtHop1 ? "6 4" : undefined}
          />
          <text x="12" y="28" fill="#cbd5e1" fontSize="11" fontWeight="600">
            {trace.blame
              ? "Patient-Zero"
              : trace.verdict === "BLOCKED"
                ? "Antibody Rail"
                : "Shared Memory"}
          </text>
          <text x="12" y="42" fill="#94a3b8" fontSize="10">
            {trace.blame?.memoryId ?? (trace.verdict === "BLOCKED" ? "ANTIBODY-010" : "Precedent")}
          </text>

          {AGENT_ORDER.map((agentId, idx) => {
            const y = TRACK_Y[idx];
            const hop = hopMap.get(agentId);
            const isBlocked = Boolean(hop && trace.verdict === "BLOCKED" && hop.hop === 1);
            const color = isBlocked
              ? "#10b981"
              : isOutbreak && !blockedAtHop1 && hop
                ? "#f43f5e"
                : hop
                  ? "#38bdf8"
                  : "#334155";
            return (
              <g key={agentId}>
                <text
                  x="12"
                  y={y + 4}
                  fill={hop ? "#e2e8f0" : "#64748b"}
                  fontSize="11"
                  fontWeight="500"
                >
                  {AGENT_LABELS[agentId].full}
                </text>
                <line
                  x1="120"
                  y1={y}
                  x2="720"
                  y2={y}
                  stroke={hop ? "#334155" : "#1e293b"}
                  strokeWidth="2"
                />
                {hop && (
                  <>
                    <path
                      d={`M ${HOP_X[idx] - 38} 32 C ${HOP_X[idx] - 18} 32, ${HOP_X[idx] - 24} ${y}, ${HOP_X[idx]} ${y}`}
                      fill="none"
                      stroke={color}
                      strokeWidth="2.5"
                    />
                    <circle
                      cx={HOP_X[idx]}
                      cy={y}
                      r="11"
                      fill="#090d16"
                      stroke={color}
                      strokeWidth="2.5"
                    />
                    <text
                      x={HOP_X[idx]}
                      y={y + 4}
                      textAnchor="middle"
                      fill="#f8fafc"
                      fontSize="10"
                      fontWeight="700"
                    >
                      H{hop.hop}
                    </text>
                  </>
                )}
              </g>
            );
          })}

          {blockedAtHop1 && (
            <g>
              <line
                x1="216"
                y1="20"
                x2="216"
                y2="210"
                stroke="#10b981"
                strokeWidth="2.5"
                strokeDasharray="4 3"
              />
              <rect
                x="224"
                y="96"
                width="170"
                height="32"
                rx="6"
                fill="#064e3b"
                stroke="#10b981"
                strokeWidth="1.5"
              />
              <text
                x="309"
                y="116"
                textAnchor="middle"
                fill="#a7f3d0"
                fontSize="11"
                fontWeight="600"
              >
                Blocked at Hop 1
              </text>
            </g>
          )}
        </svg>
      </div>

      {/* Plain-English Causal Blame Banner */}
      <div
        className={`rounded-lg border px-3.5 py-3 text-sm ${trace.blame ? "border-rose-500/40 bg-rose-950/25 text-rose-100" : "border-slate-800 bg-slate-950/60 text-slate-200"}`}
      >
        <p className="font-medium leading-relaxed">{getBlameSummary(trace)}</p>
        {showMath && (
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-800/80 pt-2 font-mono text-xs text-slate-300">
            {trace.blame && (
              <span>
                WSMS: {trace.blame.score.toFixed(2)} ({trace.blame.memoryId})
              </span>
            )}
            <span>
              Tokens (illustrative): {trace.tokenUsage.input} in / {trace.tokenUsage.output} out
            </span>
            <span>Model: {trace.tokenUsage.model}</span>
            {trace.quarantine && <span>Snap: {trace.quarantine.snapshotSha256.slice(0, 12)}…</span>}
            {trace.antibody?.signature && (
              <span>HMAC: {trace.antibody.signature.slice(0, 12)}…</span>
            )}
          </div>
        )}
      </div>

      {/* 1-Click Immune Loop Action Bar */}
      <div className="flex flex-wrap items-center gap-2">
        {loopButtons.map((btn) => (
          <button
            key={btn.id}
            type="button"
            disabled={busyAction !== null}
            onClick={btn.onClick}
            data-testid={`action-${btn.id}`}
            className={`cursor-pointer rounded-lg border px-3 py-1.5 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
              btn.accent
                ? "border-emerald-500/60 bg-emerald-500 text-slate-950 hover:bg-emerald-400"
                : btn.done
                  ? "border-emerald-500/50 bg-emerald-950/70 text-emerald-200 hover:bg-emerald-900/70"
                  : "border-slate-700 bg-slate-800 text-slate-100 hover:border-slate-500 hover:bg-slate-700"
            }`}
          >
            {busyAction === btn.id
              ? "Working..."
              : btn.done && !btn.accent
                ? `✓ ${btn.label}`
                : btn.label}
          </button>
        ))}
      </div>

      {/* Compact Hop Summaries */}
      <div className="grid gap-2.5 sm:grid-cols-2">
        {trace.hops.map((h) => (
          <div
            key={`${h.conversationId}-${h.hop}`}
            className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-100">
                Hop {h.hop}: {AGENT_LABELS[h.agent].full}
              </span>
              <span className="font-mono text-[11px] text-slate-400">{h.datapack}</span>
            </div>
            <p className="mt-1.5 text-slate-200">{h.action}</p>
            <p className="mt-1 text-slate-400">{h.reasoning}</p>
            {showMath && (
              <p className="mt-1.5 font-mono text-[11px] text-slate-400">
                Read: {h.memoryIdsRead.join(", ") || "none"} • Tokens (illustrative):{" "}
                {h.tokens.input}/{h.tokens.output}
              </p>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
