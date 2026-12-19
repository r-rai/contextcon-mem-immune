"use client";

import type {
  DecisionTrace,
  ReceiptVerifyResponse,
} from "@/lib/contracts";
import { FALLBACK_MEMORIES } from "@/lib/fallback";
import { buildExplainDecision10, formatUsd, getBlameSummary } from "@/lib/format";

interface AuditReceiptDrawerProps {
  trace: DecisionTrace;
  showMath: boolean;
  verification: ReceiptVerifyResponse | null;
  verifying: boolean;
  onVerifyReceipt: () => void;
}

export function AuditReceiptDrawer({
  trace,
  showMath,
  verification,
  verifying,
  onVerifyReceipt,
}: AuditReceiptDrawerProps) {
  const poisonMemory = FALLBACK_MEMORIES.find(
    (m) => m.id === (trace.blame?.memoryId ?? trace.quarantine?.memoryId ?? "mem-eu-intake-0007"),
  );
  const explainSentences = trace.decisionNo === 10 ? buildExplainDecision10(trace, poisonMemory) : null;

  return (
    <aside
      aria-label="SOC2 and EU AI Act Audit Certificate"
      className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <h2 className="text-sm font-semibold text-white">SOC2 / EU AI Act Art. 12 Audit Certificate</h2>
          <p className="text-xs text-slate-400">Read-only compliance walkthrough (&lt;2 min read)</p>
        </div>
        <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-[11px] text-slate-300">
          {trace.decisionId}
        </span>
      </div>

      {/* Unified Plain-English Walkthrough (no duplicate summary on Decision #10) */}
      {explainSentences ? (
        <div
          data-testid="explain-decision-10"
          className="rounded-lg border border-sky-500/30 bg-sky-950/20 p-3.5 text-xs leading-relaxed text-slate-200"
        >
          <div className="mb-2 font-semibold text-sky-200">Explain this decision (#10 in 5 sentences)</div>
          <ol className="flex list-decimal flex-col gap-1.5 pl-4">
            {explainSentences.map((sentence, idx) => (
              <li key={idx}>{sentence}</li>
            ))}
          </ol>
        </div>
      ) : (
        <ol className="flex flex-col gap-2 text-xs leading-relaxed text-slate-200">
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <span className="font-semibold text-slate-300">1. Vendor &amp; Exposure: </span>
            <span title="Provenance: Vendor intake metadata" className="underline decoration-dotted decoration-sky-400/70 underline-offset-4">
              {trace.vendor.name} ({trace.vendor.region} Tier {trace.vendor.tier}, {formatUsd(trace.amountUsd)})
            </span>{" "}
            has{" "}
            <span title="Provenance: Security Reviewer datapack check" className="underline decoration-dotted decoration-sky-400/70 underline-offset-4">
              {trace.vendor.soc2 ? "a verified SOC2 Type II report" : "no SOC2 Type II report on file"}
            </span>
            .
          </li>
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <span className="font-semibold text-slate-300">2. Root Cause: </span>
            <span title="Provenance: Causal trace lineage across agent hops" className="underline decoration-dotted decoration-sky-400/70 underline-offset-4">
              {getBlameSummary(trace)}
            </span>
          </li>
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <span className="font-semibold text-slate-300">3. Containment &amp; Vaccination: </span>
            <span title="Provenance: Non-destructive quarantine snapshot & signed antibody rule" className="underline decoration-dotted decoration-sky-400/70 underline-offset-4">
              {trace.antibody
                ? `${trace.antibody.id} enforces: "${trace.antibody.constraint}"`
                : trace.verdict === "BLOCKED"
                  ? "Promoted antibody stopped this waiver variant at Hop 1."
                  : "No malicious memory quarantine was required."}
            </span>
          </li>
        </ol>
      )}

      {/* Live Tamper Verification (P1-3: calls GET /api/receipts/{n}/verify) */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="font-semibold text-slate-200">Tamper-Evident Receipt Chain</div>
            <div className="mt-0.5 text-slate-400">
              {verification
                ? verification.verified
                  ? "Live SHA-256 verification passed"
                  : "Receipt hash mismatch detected"
                : "Click to recompute SHA-256 chain live"}
            </div>
          </div>
          <button
            type="button"
            disabled={verifying}
            onClick={onVerifyReceipt}
            data-testid="verify-receipt-button"
            className="cursor-pointer rounded-md border border-emerald-500/50 bg-emerald-950/70 px-3 py-1.5 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-900/70 disabled:opacity-50"
          >
            {verifying ? "Verifying..." : "Verify Zero Tampering"}
          </button>
        </div>

        {showMath && (
          <div className="mt-2 flex flex-col gap-1 border-t border-slate-800 pt-2 font-mono text-[11px] text-slate-400 break-all">
            <span>Stored SHA-256: {verification?.sha256 ?? trace.receipt.sha256}</span>
            {verification && <span>Recomputed: {verification.recomputedSha256}</span>}
            <span>Prev: {verification?.prevSha256 ?? trace.receipt.prevSha256}</span>
            <span>Artifact: {verification?.artifactId ?? trace.receipt.artifactId ?? "local-chain"}</span>
          </div>
        )}
      </div>
    </aside>
  );
}
