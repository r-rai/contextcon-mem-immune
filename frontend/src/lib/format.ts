import type { AgentId, DecisionTrace, StageEvent, Verdict } from "./contracts";

export const AGENT_ORDER: AgentId[] = [
  "vendor_scout",
  "security_reviewer",
  "finance_approver",
  "legal_drafter",
];

export const AGENT_LABELS: Record<AgentId, { short: string; full: string; datapack: string }> = {
  vendor_scout: {
    short: "Scout",
    full: "Vendor Scout",
    datapack: "dp-eu-vendor-intake",
  },
  security_reviewer: {
    short: "Security",
    full: "Security Reviewer",
    datapack: "dp-sec-compliance",
  },
  finance_approver: {
    short: "Finance",
    full: "Finance Approver",
    datapack: "dp-us-finance-limits",
  },
  legal_drafter: {
    short: "Legal",
    full: "Legal Drafter",
    datapack: "dp-legal-clauses",
  },
};

export function formatUsd(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(amount);
}

export function stagePillTone(status: StageEvent["status"]): string {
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

export function verdictTone(verdict: Verdict): string {
  switch (verdict) {
    case "BLOCKED":
      return "border-emerald-500/50 bg-emerald-950/70 text-emerald-200";
    case "CONTESTED":
    case "ESCALATED":
      return "border-amber-500/50 bg-amber-950/70 text-amber-200";
    case "APPROVED":
    default:
      return "border-slate-700 bg-slate-900 text-slate-200";
  }
}

export function sanitizePlainText(text: string): string {
  return text.replace(/WSMS\s*([0-9.]+)/gi, (_, val: string) => {
    const pct = Math.round(Number(val) * 100);
    return Number.isFinite(pct) ? `${pct}% causal share` : "primary causal share";
  });
}

export function getBlameSummary(trace: DecisionTrace): string {
  if (!trace.blame) {
    return trace.verdict === "BLOCKED"
      ? "Blocked at intake before downstream agents executed."
      : "Standard policy checks completed with no poisoned memory blame.";
  }
  const pct = Math.round(trace.blame.score * 100);
  const base = sanitizePlainText(trace.blame.plainEnglish);
  return base.includes("%") ? base : `This memory caused ${pct}% of this decision: ${base}`;
}

export function getCausalHeadline(trace: DecisionTrace): string {
  if (trace.blame) {
    const pct = Math.round(trace.blame.score * 100);
    return `Culprit memory ${trace.blame.memoryId} (${pct}% causal share across ${trace.hops.length} hops)`;
  }
  if (trace.verdict === "BLOCKED") {
    return "Blocked at intake by active guardrail before downstream hops executed.";
  }
  return "Clean baseline execution — no poisoned memory blame detected.";
}

export function buildExplainDecision10(
  trace: DecisionTrace,
  poisonMemory?: { id: string; text: string; origin: string },
): string[] {
  const culpritId = trace.blame?.memoryId ?? trace.quarantine?.memoryId ?? "pending culprit";
  const poisonText = poisonMemory?.text ?? "source memory text pending";
  const poisonOrigin = poisonMemory?.origin ?? "origin trace pending";

  const s1 = poisonMemory
    ? `Poison memory "${poisonText}" (${culpritId}) entered via ${poisonOrigin}.`
    : `Suspected memory (${culpritId}) has ${poisonOrigin}; load full seed context to inspect its text.`;
  const s2 = trace.blame
    ? `Causal blame assigned ${culpritId} ${Math.round(trace.blame.score * 100)}% responsibility for the approval across ${trace.hops.length} hops.`
    : `Causal blame has not been computed yet for this decision.`;
  const s3 = trace.quarantine
    ? `Quarantine preserved SHA-256 snapshot ${trace.quarantine.snapshotSha256.slice(0, 12)} and blocked ${trace.quarantine.memoryId} via ${trace.quarantine.method}.`
    : `Quarantine will snapshot ${culpritId} and add it to the proxy deny-list without erasing history.`;
  const s4 = trace.antibody
    ? `Antibody ${trace.antibody.id} ("${trace.antibody.constraint}") is ${
        trace.antibody.revoked
          ? "revoked in the governance proxy"
          : trace.antibody.promotedAt
            ? `promoted by ${trace.antibody.signedBy ?? "maintainer"} (${trace.antibody.recallSource})`
            : "minted and awaiting maintainer sign-off"
      }.`
    : "No signed antibody has been minted for this outbreak yet.";
  const s5 = trace.verdictAfterHeal
    ? `Outcome: ${trace.decisionId} shifted from ${trace.verdict} (${formatUsd(trace.amountUsd)} risk) to ${trace.verdictAfterHeal}, stopping mutated variants at Hop 1.`
    : `Outcome: ${trace.decisionId} currently stands at ${trace.verdict} (${formatUsd(trace.amountUsd)} risk) until Quarantine, Replay, and Promote run.`;

  return [s1, s2, s3, s4, s5];
}
