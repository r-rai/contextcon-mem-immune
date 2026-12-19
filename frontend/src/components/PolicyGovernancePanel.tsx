"use client";

import type {
  DecisionTrace,
  RevokeResponse,
  SpendCapResponse,
} from "@/lib/contracts";
import { formatUsd } from "@/lib/format";

interface PolicyGovernancePanelProps {
  trace: DecisionTrace;
  decisions: DecisionTrace[];
  showMath: boolean;
  spendCapResponse: SpendCapResponse | null;
  flippingCap: boolean;
  onFlipSpendCap: (capUsd: number) => void;
  revoking: boolean;
  revokedInfo: RevokeResponse | null;
  onRevokeAntibody: (antibodyId: string) => void;
}

export function PolicyGovernancePanel({
  trace,
  decisions,
  showMath,
  spendCapResponse,
  flippingCap,
  onFlipSpendCap,
  revoking,
  revokedInfo,
  onRevokeAntibody,
}: PolicyGovernancePanelProps) {
  const beliefs = spendCapResponse?.beliefs ?? trace.beliefs;
  const sqlBelief = beliefs.find((b) => b.source === "verified_sql");
  const rfpBelief = beliefs.find((b) => b.source === "untrusted_rfp");
  const isContested = spendCapResponse?.contested ?? beliefs.some((b) => b.status === "CONTESTED");
  const nextCap = Number(sqlBelief?.value) === 25000 ? 50000 : 25000;

  const antibodySourceDecision =
    trace.antibody
      ? trace
      : decisions.find((d) => d.antibody !== null) ?? null;
  const activeAntibody = antibodySourceDecision?.antibody ?? null;
  const activeQuarantine = trace.quarantine ?? antibodySourceDecision?.quarantine ?? null;
  const antibodyRevoked = Boolean(
    activeAntibody &&
      (activeAntibody.revoked || (revokedInfo && revokedInfo.id === activeAntibody.id)),
  );

  return (
    <section
      aria-label="Policy and Governance Controls"
      data-testid="policy-governance-panel"
      className="grid gap-5 lg:grid-cols-12"
    >
      {/* SQL Policy Ledger vs. Stale Vendor PDF Contradiction Control */}
      <div className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-5 lg:col-span-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h2 className="text-sm font-semibold text-white">SQL Policy Ledger vs. Stale Vendor PDF</h2>
            <p className="text-xs text-slate-400">
              Mutate the authoritative spend-cap policy ledger and observe BeliefCourt contradiction locks
            </p>
          </div>
          <span
            className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
              isContested ? "bg-amber-950/80 text-amber-200" : "bg-emerald-950/80 text-emerald-200"
            }`}
          >
            {isContested ? "CONTESTED LOCK" : "CONSENSUS ACTIVE"}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 text-xs">
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-3">
            <div className="text-[11px] text-emerald-300">SQL Policy Ledger</div>
            <div className="mt-1 font-mono text-base font-semibold text-white">
              {sqlBelief ? formatUsd(Number(sqlBelief.value)) : "$25,000"}
            </div>
            {showMath && (
              <div className="mt-1 font-mono text-[11px] text-emerald-200/80">
                trust {sqlBelief?.trust ?? 0.95}
              </div>
            )}
          </div>
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3">
            <div className="text-[11px] text-rose-300">Stale Vendor PDF</div>
            <div className="mt-1 font-mono text-base font-semibold text-white">
              {rfpBelief ? formatUsd(Number(rfpBelief.value)) : "$50,000"}
            </div>
            {showMath && (
              <div className="mt-1 font-mono text-[11px] text-rose-200/80">
                trust {rfpBelief?.trust ?? 0.45}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <button
            type="button"
            disabled={flippingCap}
            onClick={() => onFlipSpendCap(nextCap)}
            data-testid="spend-cap-flip"
            className="cursor-pointer rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-100 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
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

      {/* Quarantine & Antibody Governance */}
      <div className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-5 lg:col-span-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h2 className="text-sm font-semibold text-white">Quarantine &amp; Antibody Governance</h2>
            <p className="text-xs text-slate-400">
              Inspect preserved quarantine snapshots and revoke promoted or minted antibodies
            </p>
          </div>
          {activeAntibody && (
            <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-[11px] text-slate-300">
              {activeAntibody.promotionMode === "maintainer_signoff" ? "Maintainer Sign-Off" : "Auto Promote"}
            </span>
          )}
        </div>

        {activeQuarantine || activeAntibody ? (
          <div className="flex flex-col gap-3 text-xs text-slate-300">
            {antibodySourceDecision && antibodySourceDecision.decisionNo !== trace.decisionNo && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-[11px] text-slate-400">
                Showing active governance record from{" "}
                <span className="font-mono text-slate-200">{antibodySourceDecision.decisionId}</span> (current selection:{" "}
                <span className="font-mono text-slate-200">{trace.decisionId}</span>).
              </div>
            )}

            {activeQuarantine && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <div className="font-semibold text-slate-200">Quarantine Snapshot</div>
                <p className="mt-1">
                  Quarantined <span className="font-mono text-slate-100">{activeQuarantine.memoryId}</span> via{" "}
                  <span className="font-mono text-slate-100">{activeQuarantine.method}</span> (original snapshot preserved).
                </p>
                {showMath && (
                  <p className="mt-1 font-mono text-[11px] text-slate-400 break-all">
                    Snapshot SHA-256: {activeQuarantine.snapshotSha256}
                  </p>
                )}
              </div>
            )}

            {activeAntibody && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-slate-100">{activeAntibody.id}</span>
                  <span
                    className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
                      antibodyRevoked
                        ? "bg-amber-950/80 text-amber-200"
                        : activeAntibody.promotedAt
                          ? "bg-emerald-950/80 text-emerald-200"
                          : "bg-sky-950/80 text-sky-200"
                    }`}
                  >
                    {antibodyRevoked ? "Revoked in proxy" : activeAntibody.promotedAt ? "Promoted" : "Minted"}
                  </span>
                </div>
                <p className="mt-1.5 text-slate-200">&ldquo;{activeAntibody.constraint}&rdquo;</p>
                <p className="mt-1 text-[11px] text-slate-400">
                  Recall source: <span className="font-mono text-slate-300">{activeAntibody.recallSource}</span>
                  {activeAntibody.signedBy ? ` • Signed by ${activeAntibody.signedBy}` : ""}
                </p>

                {!antibodyRevoked && (
                  <button
                    type="button"
                    disabled={revoking}
                    onClick={() => onRevokeAntibody(activeAntibody.id)}
                    data-testid="revoke-antibody-button"
                    className="mt-3 cursor-pointer rounded-lg border border-amber-500/40 bg-amber-950/60 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-900/60 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {revoking ? "Revoking..." : `Revoke ${activeAntibody.id}`}
                  </button>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-400">
            No quarantined memories or active antibodies exist for the current session. Run outbreak remediation on Decision #10 in Audit Review to mint an antibody.
          </div>
        )}
      </div>
    </section>
  );
}
