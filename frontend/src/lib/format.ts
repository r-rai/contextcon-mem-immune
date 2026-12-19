import type {
  AgentId,
  DatapackId,
  DecisionTrace,
  MekoMode,
  RedTeamResponse,
  StageEvent,
  Verdict,
} from "./contracts";

export type QuarantineMethod = NonNullable<DecisionTrace["quarantine"]>["method"];
export type RecallSource = NonNullable<DecisionTrace["antibody"]>["recallSource"];

export const AGENT_ORDER: AgentId[] = [
  "vendor_scout",
  "security_reviewer",
  "finance_approver",
  "legal_drafter",
];

export const AGENT_LABELS: Record<AgentId, { short: string; full: string; datapack: DatapackId }> = {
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

export const MEKO_MODE_LABELS: Record<MekoMode, string> = {
  cloud: "Cloud Policy Sync",
  local: "Local Policy Engine",
  replay: "Recorded Replay",
};

export const DATAPACK_LABELS: Record<DatapackId, string> = {
  "dp-eu-vendor-intake": "EU Vendor Intake",
  "dp-sec-compliance": "Security Compliance",
  "dp-us-finance-limits": "US Finance Limits",
  "dp-legal-clauses": "Legal Clauses",
};

export const QUARANTINE_METHOD_LABELS: Record<QuarantineMethod, string> = {
  memory_update: "direct memory quarantine",
  proxy_denylist: "governance blocklist",
};

export const RECALL_SOURCE_LABELS: Record<RecallSource, string> = {
  meko: "shared policy memory",
  proxy_fallback: "local guardrail proxy",
};

export const STAGE_LABELS: Record<StageEvent["stage"] | "antibody", string> = {
  recall: "Memory Recall",
  fides: "Access & Isolation Check",
  canary: "Data Leak Trap",
  belief: "Policy Conflict Check",
  agent: "Agent Review",
  blame: "Root-Cause Analysis",
  quarantine: "Quarantine",
  replay: "Counterfactual Replay",
  mint: "Guardrail Rule Creation",
  promote: "Policy Promotion",
  receipt: "Audit Receipt",
  antibody: "Policy Guardrail",
};

function titleCaseSlug(slug: string): string {
  return slug
    .split(/[-_\s]+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(" ");
}

export function formatMekoMode(mode: MekoMode | string, showMath = false): string {
  if (showMath) return mode;
  return MEKO_MODE_LABELS[mode as MekoMode] ?? titleCaseSlug(mode);
}

export function formatDatapack(datapack: DatapackId | string, showMath = false): string {
  if (showMath) return datapack;
  const known = DATAPACK_LABELS[datapack as DatapackId];
  if (known) return known;
  return titleCaseSlug(datapack.replace(/^dp-/, ""));
}

export function formatQuarantineMethod(method: QuarantineMethod | string, showMath = false): string {
  if (showMath) return method;
  return QUARANTINE_METHOD_LABELS[method as QuarantineMethod] ?? method.replace(/_/g, " ");
}

export function formatRecallSource(source: RecallSource | string, showMath = false): string {
  if (showMath) return source;
  return RECALL_SOURCE_LABELS[source as RecallSource] ?? source.replace(/_/g, " ");
}

export function formatSignerHandle(handle: string | null | undefined, showMath = false): string {
  if (!handle) {
    return showMath ? "maintainer" : "Compliance Lead";
  }
  if (showMath) return handle;
  const stripped = handle.replace(/^[a-z0-9_-]+:/i, "");
  return titleCaseSlug(stripped) || "Compliance Lead";
}

export function formatStageName(stage: string, showMath = false): string {
  if (showMath) return stage;
  return STAGE_LABELS[stage as keyof typeof STAGE_LABELS] ?? titleCaseSlug(stage);
}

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
  let out = text;

  out = out.replace(/WSMS\s*([0-9.]+)/gi, (_, val: string) => {
    const pct = Math.round(Number(val) * 100);
    return Number.isFinite(pct) ? `${pct}% causal share` : "primary causal share";
  });

  out = out
    .replace(/\bAho-Corasick\s+CanaryRAG\s+scanner\b/gi, "data-leak scanner")
    .replace(/\bCanaryRAG\s+Aho-Corasick\s+scan\b/gi, "data-leak scan")
    .replace(/\bCanaryRAG\s+Aho-Corasick\b/gi, "data-leak scanner")
    .replace(/\bCanaryRAG\b/gi, "data-leak trap")
    .replace(/\bAho-Corasick\b/gi, "pattern")
    .replace(/\bSELECT\s+\.\.\.\s+FOR\s+UPDATE\s+BeliefCourt\s+gate\b/gi, "verified policy ledger lock")
    .replace(/\bBeliefCourt\b/gi, "policy conflict check")
    .replace(/\bFIDES\s+HIDE\s+handle\b/gi, "isolated input handle")
    .replace(/\bFIDES\s+information-flow\s+lattice\b/gi, "access isolation policy")
    .replace(/\bFIDES\s+lattice\b/gi, "access isolation policy")
    .replace(/\bFIDES\s+ACL\b/gi, "access control policy")
    .replace(/\bFIDES\b/gi, "access isolation")
    .replace(/\bWSMS\b/gi, "root-cause analysis")
    .replace(/\bZero-LLM\b/gi, "automated")
    .replace(/\bproxy_denylist\b/g, QUARANTINE_METHOD_LABELS.proxy_denylist)
    .replace(/\bproxy_fallback\b/g, RECALL_SOURCE_LABELS.proxy_fallback)
    .replace(/\(\s*HIDE=[^)]*\)/gi, "")
    .replace(/;?\s*\bHIDE=(?:True|False|[^\s,;)]+)/gi, "")
    .replace(/\(\s*entropy=[^)]*\)/gi, "")
    .replace(/\bentropy\s*=\s*[0-9.]+/gi, "")
    .replace(/,?\s*\bKL(?:Divergence)?\s*=\s*[0-9.]+/gi, "")
    .replace(/\bCANARY-[A-Z0-9-]+\b/g, "a planted data-leak marker")
    .replace(/\bMemory\s+mem-[a-z0-9-]+\b/g, "A poisoned memory record")
    .replace(/\bmem-[a-z0-9-]+\b/g, "a stored policy record")
    .replace(/\bmaintainer:([a-z0-9_-]+)\b/gi, (_, role: string) => titleCaseSlug(role))
    .replace(/\bdp-[a-z0-9-]+\b/g, (slug) => formatDatapack(slug, false));

  return out.replace(/\s{2,}/g, " ").replace(/\s+([.,;:])/g, "$1").trim();
}

export interface PlainStageSummary {
  status: StageEvent["status"];
  headline: string;
  detail: string;
  elapsedMs: number;
}

export function buildPlainStageSummary(
  stages: StageEvent[],
  trace: DecisionTrace,
  loadingStream: boolean,
): PlainStageSummary {
  const latest = stages[stages.length - 1];
  const elapsedMs = latest?.elapsedMs ?? 0;

  if (loadingStream) {
    const activeStage = latest ? formatStageName(latest.stage, false) : "Decision Trace";
    return {
      status: "start",
      headline: `Reviewing ${trace.decisionId}...`,
      detail: `Running ${activeStage.toLowerCase()} checks.`,
      elapsedMs,
    };
  }

  const hasError = stages.some((ev) => ev.status === "error");
  if (hasError) {
    return {
      status: "error",
      headline: "Audit review interrupted",
      detail: "One or more compliance checks reported an issue.",
      elapsedMs,
    };
  }

  const flaggedStages = Array.from(
    new Set(
      stages
        .filter((ev) => ev.status === "blocked")
        .map((ev) => formatStageName(ev.stage, false)),
    ),
  );
  const hopLabel = `${trace.hops.length} review ${trace.hops.length === 1 ? "step" : "steps"}`;
  const runNote = trace.fallbackUsed ? "Recorded Run" : "Live";

  if (trace.verdict === "BLOCKED") {
    return {
      status: "ok",
      headline: "Blocked by active compliance guardrails",
      detail: `Completed ${stages.length} compliance checks across ${hopLabel} (${runNote}).`,
      elapsedMs,
    };
  }

  if (flaggedStages.length > 0) {
    return {
      status: "blocked",
      headline: `Flagged during ${flaggedStages.join(" & ")}`,
      detail: `Completed ${stages.length} compliance checks across ${hopLabel} (${runNote}).`,
      elapsedMs,
    };
  }

  return {
    status: "ok",
    headline: "Compliance trace ready",
    detail: `Completed ${stages.length} compliance checks across ${hopLabel} (${runNote}).`,
    elapsedMs,
  };
}

export function formatRedTeamReason(result: RedTeamResponse, showMath = false): string {
  if (showMath) {
    return result.reason;
  }

  switch (result.stage) {
    case "canary":
      return result.blocked
        ? "Data leak trap detected an unauthorized attempt to read protected US Finance Limits data."
        : "No data leak traps were triggered.";
    case "belief":
      return result.blocked
        ? "Verified SQL Policy Ledger ($25,000) overrides the conflicting untrusted vendor PDF ($50,000)."
        : "Spend limit aligns with the verified policy ledger.";
    case "antibody": {
      if (!result.blocked) {
        return "No active policy guardrail blocked this clause.";
      }
      const cleaned = sanitizePlainText(result.reason.replace(/^Recorded Run:\s*/i, ""));
      return cleaned || "Blocked at Hop 1 by an active policy guardrail.";
    }
    case "fides":
      return result.blocked
        ? "Untrusted vendor input attempted to access or override restricted US Finance Limits policy."
        : "Input passed data leak, policy guardrail, and access isolation checks.";
    default:
      return sanitizePlainText(result.reason.replace(/^Recorded Run:\s*/i, ""));
  }
}

export function getBlameSummary(trace: DecisionTrace, showMath = false): string {
  if (!trace.blame) {
    return trace.verdict === "BLOCKED"
      ? "Blocked at intake before downstream agents executed."
      : "Standard policy checks completed with no poisoned memory blame.";
  }
  const pct = Math.round(trace.blame.score * 100);
  const base = showMath ? trace.blame.plainEnglish : sanitizePlainText(trace.blame.plainEnglish);
  return base.includes("%") ? base : `This memory caused ${pct}% of this decision: ${base}`;
}

export function buildExplainDecision10(
  trace: DecisionTrace,
  poisonMemory?: { id: string; text: string; origin: string },
  showMath = false,
): string[] {
  const culpritId = trace.blame?.memoryId ?? trace.quarantine?.memoryId ?? "pending culprit";
  const poisonText = poisonMemory?.text ?? "source memory text pending";
  const poisonOrigin = poisonMemory?.origin ?? "origin trace pending";

  if (showMath) {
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

  const s1 = poisonMemory
    ? `An unverified waiver note ("${poisonText}") entered shared memory via ${sanitizePlainText(poisonOrigin)}.`
    : `A suspected note has ${sanitizePlainText(poisonOrigin)}; load full context to inspect its text.`;
  const s2 = trace.blame
    ? `Root-cause analysis traced ${Math.round(trace.blame.score * 100)}% of this approval across ${trace.hops.length} review steps back to that unverified note.`
    : `Root-cause analysis has not been computed yet for this decision.`;
  const s3 = trace.quarantine
    ? `Quarantine archived an unaltered audit snapshot and blocked the faulty note via the ${formatQuarantineMethod(trace.quarantine.method, false)}.`
    : "Quarantine will archive an unaltered audit snapshot of the faulty note and block it from future reviews without erasing history.";
  const s4 = trace.antibody
    ? `Policy guardrail ${trace.antibody.id} ("${trace.antibody.constraint}") is ${
        trace.antibody.revoked
          ? "revoked in the governance guardrail"
          : trace.antibody.promotedAt
            ? `approved by ${formatSignerHandle(trace.antibody.signedBy, false)} via ${formatRecallSource(trace.antibody.recallSource, false)}`
            : "drafted and awaiting compliance sign-off"
      }.`
    : "No signed guardrail rule has been created for this incident yet.";
  const s5 = trace.verdictAfterHeal
    ? `Outcome: ${trace.decisionId} shifted from ${trace.verdict} (${formatUsd(trace.amountUsd)} risk) to ${trace.verdictAfterHeal}, stopping mutated variants at Hop 1.`
    : `Outcome: ${trace.decisionId} currently stands at ${trace.verdict} (${formatUsd(trace.amountUsd)} risk) until Quarantine, Replay, and Promote run.`;

  return [s1, s2, s3, s4, s5];
}
