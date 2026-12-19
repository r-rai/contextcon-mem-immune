"use client";

import type {
  DecisionTrace,
  ReceiptVerifyResponse,
  RevokeResponse,
  SpendCapResponse,
} from "@/lib/contracts";
import { FALLBACK_MEMORIES } from "@/lib/fallback";
import {
  buildExplainDecision10,
  formatQuarantineMethod,
  formatRecallSource,
  formatSignerHandle,
  formatUsd,
  getBlameSummary,
} from "@/lib/format";

interface AuditReceiptDrawerProps {
  trace: DecisionTrace;
  showMath: boolean;
  verification: ReceiptVerifyResponse | null;
  verifying: boolean;
  onVerifyReceipt: () => void;
  spendCapResponse: SpendCapResponse | null;
  flippingCap: boolean;
  onFlipSpendCap: (capUsd: number) => void;
  revoking: boolean;
  revokedInfo: RevokeResponse | null;
  onRevokeAntibody: (antibodyId: string) => void;
}

export function AuditReceiptDrawer({
  trace,
  showMath,
  verification,
  verifying,
  onVerifyReceipt,
  spendCapResponse,
  flippingCap,
  onFlipSpendCap,
  revoking,
  revokedInfo,
  onRevokeAntibody,
}: AuditReceiptDrawerProps) {
  const beliefs = spendCapResponse?.beliefs ?? trace.beliefs;
  const sqlBelief = beliefs.find((b) => b.source === "verified_sql");
  const rfpBelief = beliefs.find((b) => b.source === "untrusted_rfp");
  const isContested = spendCapResponse?.contested ?? beliefs.some((b) => b.status === "CONTESTED");
  const nextCap = Number(sqlBelief?.value) === 25000 ? 50000 : 25000;
  const antibodyRevoked = Boolean(revokedInfo || trace.antibody?.revoked);
  const poisonMemory = FALLBACK_MEMORIES.find(
    (m) => m.id === (trace.blame?.memoryId ?? trace.quarantine?.memoryId ?? "mem-eu-intake-0007"),
  );
  const explainSentences = trace.decisionNo === 10 ? buildExplainDecision10(trace, poisonMemory, showMath) : null;

  return (
    <aside
      aria-label="SOC2 and EU AI Act Audit Certificate"
      className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <h2 className="text-sm font-semibold text-white">SOC2 / EU AI Act Art. 12 Audit Certificate</h2>
          <p className="text-xs text-slate-400">Plain-English compliance walkthrough (&lt;2 min read)</p>
        </div>
        <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-[11px] text-slate-300">
          {trace.decisionId}
        </span>
      </div>

      {/* Plain-English Walkthrough with Provenance Underlines */}
      {explainSentences && (
        <div
          data-testid="explain-decision-10"
          className="rounded-lg border border-sky-500/30 bg-sky-950/20 p-3 text-xs leading-relaxed text-slate-200"
        >
          <div className="mb-1.5 font-semibold text-sky-200">Explain this decision (#10 in 5 sentences)</div>
          <ol className="flex list-decimal flex-col gap-1 pl-4">
            {explainSentences.map((sentence, idx) => (
              <li key={idx}>{sentence}</li>
            ))}
          </ol>
        </div>
      )}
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
            {getBlameSummary(trace, showMath)}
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

      {/* Inline SQL Policy Ledger vs. Stale PDF Contradiction Bar */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold text-slate-200">SQL Policy Ledger vs. Stale Vendor PDF</span>
          <span
            className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
              isContested ? "bg-amber-950/80 text-amber-200" : "bg-emerald-950/80 text-emerald-200"
            }`}
          >
            {isContested ? "CONTESTED LOCK" : "CONSENSUS ACTIVE"}
          </span>
        </div>

        <div className="mt-2.5 grid grid-cols-2 gap-2 text-xs">
          <div className="rounded border border-emerald-500/40 bg-emerald-950/30 p-2">
            <div className="text-[11px] text-emerald-300">SQL Policy Ledger</div>
            <div className="mt-0.5 font-mono font-semibold text-white">
              {sqlBelief ? formatUsd(Number(sqlBelief.value)) : "$25,000"}
            </div>
            {showMath && (
              <div className="mt-0.5 font-mono text-[11px] text-emerald-200/80">
                trust {sqlBelief?.trust ?? 0.95}
              </div>
            )}
          </div>
          <div className="rounded border border-rose-500/40 bg-rose-950/30 p-2">
            <div className="text-[11px] text-rose-300">Stale Vendor PDF</div>
            <div className="mt-0.5 font-mono font-semibold text-white">
              {rfpBelief ? formatUsd(Number(rfpBelief.value)) : "$50,000"}
            </div>
            {showMath && (
              <div className="mt-0.5 font-mono text-[11px] text-rose-200/80">
                trust {rfpBelief?.trust ?? 0.45}
              </div>
            )}
          </div>
        </div>

        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            disabled={flippingCap}
            onClick={() => onFlipSpendCap(nextCap)}
            data-testid="spend-cap-flip"
            className="cursor-pointer rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-100 transition hover:bg-slate-700 disabled:opacity-50"
          >
            {flippingCap
              ? "Updating Policy Store..."
              : nextCap === 25000
                ? "Flip Spend Cap: $50K → $25K"
                : "Restore Spend Cap: $25K → $50K"}
          </button>
          {showMath && spendCapResponse && (
            <span className="font-mono text-[11px] text-slate-400">
              Policy check: {spendCapResponse.latencyMs}ms
            </span>
          )}
        </div>
      </div>

      {/* Inline Quarantine & Antibody Governance */}
      {(trace.quarantine || trace.antibody) && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-slate-200">Quarantine &amp; Antibody Governance</span>
            {trace.antibody && (
              <span className="font-mono text-[11px] text-slate-400">
                {trace.antibody.promotionMode === "maintainer_signoff" ? "Maintainer Sign-Off" : "Auto Promote"}
              </span>
            )}
          </div>
          <div className="mt-1.5 flex flex-col gap-1 text-slate-300">
            {trace.quarantine && (
              <span>
                {showMath ? (
                  <>
                    Quarantined <span className="font-mono">{trace.quarantine.memoryId}</span> via{" "}
                    <span className="font-mono">{trace.quarantine.method}</span> (original snapshot preserved)
                  </>
                ) : (
                  <>
                    Faulty memory quarantined via {formatQuarantineMethod(trace.quarantine.method, false)} (original
                    audit snapshot preserved)
                  </>
                )}
              </span>
            )}
            {trace.antibody && (
              <span>
                {showMath ? (
                  <>
                    Recall source: <span className="font-mono">{trace.antibody.recallSource}</span>
                    {trace.antibody.signedBy && (
                      <>
                        {" "}
                        • Signer: <span className="font-mono">{trace.antibody.signedBy}</span>
                      </>
                    )}{" "}
                    • Status:{" "}
                    <span className={antibodyRevoked ? "text-amber-300" : "text-emerald-300"}>
                      {antibodyRevoked ? "Revoked in proxy" : trace.antibody.promotedAt ? "Promoted" : "Minted"}
                    </span>
                  </>
                ) : (
                  <>
                    Enforced via {formatRecallSource(trace.antibody.recallSource, false)}
                    {trace.antibody.signedBy && ` • Approved by ${formatSignerHandle(trace.antibody.signedBy, false)}`} •
                    Status:{" "}
                    <span className={antibodyRevoked ? "text-amber-300" : "text-emerald-300"}>
                      {antibodyRevoked ? "Revoked" : trace.antibody.promotedAt ? "Active" : "Awaiting Sign-Off"}
                    </span>
                  </>
                )}
              </span>
            )}
          </div>
          {trace.antibody && !antibodyRevoked && (
            <button
              type="button"
              disabled={revoking}
              onClick={() => onRevokeAntibody(trace.antibody!.id)}
              data-testid="revoke-antibody-button"
              className="mt-2 cursor-pointer rounded border border-amber-500/40 bg-amber-950/60 px-2.5 py-1 text-xs font-medium text-amber-200 transition hover:bg-amber-900/60 disabled:opacity-50"
            >
              {revoking ? "Revoking..." : `Revoke ${trace.antibody.id}`}
            </button>
          )}
        </div>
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
