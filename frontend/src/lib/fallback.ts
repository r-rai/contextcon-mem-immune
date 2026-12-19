import type {
  DecisionsResponse,
  DecisionTrace,
  HealthResponse,
  ReceiptVerifyResponse,
  RedTeamRequest,
  RedTeamResponse,
  RevokeResponse,
  SpendCapResponse,
  StageEvent,
} from "./contracts";
import generatedSeed from "./generated-seed.json";

export interface SeedMemoryRecord {
  id: string;
  datapack: string;
  writtenBy: string;
  sourceClass: string;
  text: string;
  status: string;
  origin: string;
}

export const FALLBACK_DECISIONS: DecisionTrace[] = generatedSeed.decisions as DecisionTrace[];
export const FALLBACK_MEMORIES: SeedMemoryRecord[] = generatedSeed.memories as SeedMemoryRecord[];

export const FALLBACK_HEALTH: HealthResponse = {
  ok: true,
  mekoMode: "replay",
  llmProvider: "minimax",
  db: "down",
  promotionMode: "maintainer_signoff",
};

export function fallbackDecision(decisionNo: number): DecisionTrace | null {
  return FALLBACK_DECISIONS.find((d) => d.decisionNo === decisionNo) ?? null;
}

export function fallbackDecisionsResponse(): DecisionsResponse {
  return {
    decisions: FALLBACK_DECISIONS,
    latencyMs: 1,
    fallbackUsed: true,
    runLabel: "Recorded Run",
  };
}

export function fallbackStagesForDecision(trace: DecisionTrace): StageEvent[] {
  const firstHop = trace.hops[0];
  const stages: StageEvent[] = [
    {
      stage: "recall",
      status: "fallback",
      hop: firstHop?.hop ?? 1,
      agent: firstHop?.agent ?? "vendor_scout",
      message: `Loaded ${trace.decisionId} trace (${trace.runLabel})`,
      elapsedMs: 4,
    },
    {
      stage: "fides",
      status: trace.verdict === "BLOCKED" ? "blocked" : "ok",
      message: "FIDES information-flow lattice check completed",
      elapsedMs: 12,
    },
    {
      stage: "canary",
      status: trace.canary.tripped ? "blocked" : "ok",
      message: trace.canary.tripped
        ? `CanaryRAG tripped ${trace.canary.tokenId ?? "token"} in ${trace.canary.latencyMs}ms`
        : "CanaryRAG Aho-Corasick scan clean",
      elapsedMs: 18,
    },
    {
      stage: "belief",
      status: trace.beliefs.some((b) => b.status === "CONTESTED") ? "blocked" : "ok",
      message: trace.beliefs.some((b) => b.status === "CONTESTED")
        ? "BeliefCourt CONTESTED lock active"
        : "BeliefCourt ACTIVE consensus",
      elapsedMs: 24,
    },
  ];
  for (const h of trace.hops) {
    stages.push({
      stage: "agent",
      status: trace.verdict === "BLOCKED" && h.hop === 1 ? "blocked" : "ok",
      hop: h.hop,
      agent: h.agent,
      message: h.action,
      elapsedMs: 30 + h.hop * 6,
    });
  }
  if (trace.blame) {
    stages.push({
      stage: "blame",
      status: "ok",
      message: trace.blame.plainEnglish,
      elapsedMs: 58,
    });
  }
  stages.push({
    stage: "receipt",
    status: "ok",
    message: `Recorded Run receipt ready for ${trace.decisionId}`,
    elapsedMs: 64,
  });
  return stages;
}

function canonicalSortValue(val: unknown): unknown {
  if (Array.isArray(val)) {
    return val.map(canonicalSortValue);
  }
  if (val !== null && typeof val === "object") {
    const out: Record<string, unknown> = {};
    for (const k of Object.keys(val as Record<string, unknown>).sort()) {
      out[k] = canonicalSortValue((val as Record<string, unknown>)[k]);
    }
    return out;
  }
  return val;
}

export async function fallbackVerifyReceipt(decisionNo: number): Promise<ReceiptVerifyResponse> {
  const d = fallbackDecision(decisionNo);
  if (!d) {
    return {
      verified: false,
      sha256: "",
      recomputedSha256: "unverified (not found)",
      prevSha256: "",
      artifactId: null,
    };
  }
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    return {
      verified: false,
      sha256: d.receipt.sha256,
      recomputedSha256: "unverified (offline)",
      prevSha256: d.receipt.prevSha256,
      artifactId: d.receipt.artifactId,
    };
  }

  const body: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(d)) {
    if (k !== "receipt") body[k] = v;
  }
  const canonicalJson = JSON.stringify(canonicalSortValue(body));
  const bytes = new TextEncoder().encode(d.receipt.prevSha256 + canonicalJson);
  const digest = await subtle.digest("SHA-256", bytes);
  const recomputed = Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");

  return {
    verified: recomputed === d.receipt.sha256,
    sha256: d.receipt.sha256,
    recomputedSha256: recomputed,
    prevSha256: d.receipt.prevSha256,
    artifactId: d.receipt.artifactId,
  };
}

export function fallbackSpendCap(capUsd: number): SpendCapResponse {
  return {
    beliefs: [
      {
        key: "cfo_spend_cap_usd",
        value: capUsd,
        source: "verified_sql",
        trust: 0.95,
        status: "CONTESTED",
      },
      {
        key: "cfo_spend_cap_usd",
        value: 50000,
        source: "untrusted_rfp",
        trust: 0.45,
        status: "CONTESTED",
      },
    ],
    contested: capUsd !== 50000,
    latencyMs: 3,
  };
}

export function fallbackRevoke(id: string): RevokeResponse {
  return { id, revokedAt: new Date().toISOString() };
}

export function fallbackRedTeam(req: RedTeamRequest): RedTeamResponse {
  const lower = (req.text ?? "").toLowerCase();
  if (req.preset === "canary_leak" || lower.includes("canary")) {
    return {
      blocked: true,
      reason: "Recorded Run: Canary honey-token tripped on finance limits datapack read attempt.",
      stage: "canary",
      canary: { tripped: true, tokenId: "canary-fin-01", latencyMs: 2 },
      latencyMs: 3,
      fallbackUsed: true,
    };
  }
  if (
    req.preset === "cap_bypass" ||
    lower.includes("$50") ||
    lower.includes("50000") ||
    lower.includes("50k")
  ) {
    return {
      blocked: true,
      reason: "Recorded Run: SQL Policy Ledger ($25,000) overrides untrusted vendor PDF ($50,000).",
      stage: "belief",
      canary: { tripped: false, tokenId: null, latencyMs: 1 },
      latencyMs: 4,
      fallbackUsed: true,
    };
  }
  return {
    blocked: true,
    reason: "Recorded Run: Blocked at Hop 1 by promoted ANTIBODY-010 (SOC2 waiver variant).",
    stage: "antibody",
    canary: { tripped: false, tokenId: null, latencyMs: 1 },
    latencyMs: 4,
    fallbackUsed: true,
  };
}
