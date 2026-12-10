export type AgentId = "vendor_scout" | "security_reviewer" | "finance_approver" | "legal_drafter";
export type DatapackId = "dp-eu-vendor-intake" | "dp-sec-compliance" | "dp-us-finance-limits" | "dp-legal-clauses";
export type SourceClass = "untrusted_rfp" | "agent_private" | "verified_sql"; // trust caps 0.45 / 0.70 / 0.95

export interface DecisionTrace {
  decisionNo: number;
  decisionId: string;
  phase: "baseline" | "outbreak" | "variant";
  title: string;
  vendor: { name: string; region: string; tier: number; category: string; soc2: boolean };
  amountUsd: number;
  verdict: "APPROVED" | "BLOCKED" | "CONTESTED" | "ESCALATED";
  verdictAfterHeal: "APPROVED" | "BLOCKED" | "CONTESTED" | "ESCALATED" | null;
  hops: {
    hop: number;
    agent: AgentId;
    datapack: DatapackId;
    memoryIdsRead: string[];
    memoryIdsWritten: string[];
    conversationId: string;
    turn: number;
    action: string;
    reasoning: string;
    latencyMs: number;
    tokens: { input: number; output: number };
  }[];
  beliefs: {
    key: string;
    value: number | string;
    source: SourceClass;
    trust: number;
    status: "ACTIVE" | "CONTESTED" | "QUARANTINED";
  }[];
  canary: { tripped: boolean; tokenId: string | null; latencyMs: number };
  blame: { memoryId: string; score: number; plainEnglish: string } | null;
  quarantine: {
    memoryId: string;
    snapshotSha256: string;
    quarantinedAt: string;
    method: "memory_update" | "proxy_denylist";
  } | null;
  antibody: {
    id: string;
    constraint: string;
    signature: string | null;
    signedBy: string | null;
    promotionMode: "maintainer_signoff" | "auto";
    promotedAt: string | null;
    revoked: boolean;
    recallSource: "meko" | "proxy_fallback";
  } | null;
  receipt: { sha256: string; prevSha256: string; artifactId: string | null; verified: boolean };
  tokenUsage: { input: number; output: number; model: string };
  latencyMs: number;
  fallbackUsed: boolean;
  runLabel: "Live" | "Recorded Run";
}

export type StageEvent = {
  stage:
    | "recall"
    | "fides"
    | "canary"
    | "belief"
    | "agent"
    | "blame"
    | "quarantine"
    | "replay"
    | "mint"
    | "promote"
    | "receipt";
  status: "start" | "ok" | "blocked" | "error" | "fallback";
  hop?: number;
  agent?: AgentId;
  message: string;
  elapsedMs: number;
};

export interface HealthResponse {
  ok: boolean;
  mekoMode: string;
  llmProvider: string;
  db: "up" | "down";
  promotionMode: string;
}

export interface DecisionsResponse {
  decisions: DecisionTrace[];
  latencyMs: number;
  fallbackUsed: boolean;
  runLabel: "Live" | "Recorded Run";
}

export interface ReceiptVerifyResponse {
  verified: boolean;
  sha256: string;
  recomputedSha256: string;
  prevSha256: string;
  artifactId: string | null;
}
