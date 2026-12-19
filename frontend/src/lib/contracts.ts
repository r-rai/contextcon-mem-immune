export type AgentId = "vendor_scout" | "security_reviewer" | "finance_approver" | "legal_drafter";
export type DatapackId =
  "dp-eu-vendor-intake" | "dp-sec-compliance" | "dp-us-finance-limits" | "dp-legal-clauses";
export type SourceClass = "untrusted_rfp" | "agent_private" | "verified_sql"; // trust caps 0.45 / 0.70 / 0.95
export type MekoMode = "cloud" | "local" | "replay";
export type PromotionMode = "maintainer_signoff" | "auto";
export type Verdict = "APPROVED" | "BLOCKED" | "CONTESTED" | "ESCALATED";

export interface BeliefItem {
  key: string;
  value: number | string;
  source: SourceClass;
  trust: number;
  status: "ACTIVE" | "CONTESTED" | "QUARANTINED";
}

export interface CanaryStatus {
  tripped: boolean;
  tokenId: string | null;
  latencyMs: number;
}

export interface DecisionTrace {
  decisionNo: number;
  decisionId: string;
  phase: "baseline" | "outbreak" | "variant";
  title: string;
  vendor: { name: string; region: string; tier: number; category: string; soc2: boolean };
  amountUsd: number;
  verdict: Verdict;
  verdictAfterHeal: Verdict | null;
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
  beliefs: BeliefItem[];
  canary: CanaryStatus;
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
    promotionMode: PromotionMode;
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
  mekoMode: MekoMode;
  llmProvider: string;
  db: "up" | "down";
  promotionMode: PromotionMode;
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

export interface PromoteRequest {
  signedBy: string;
}

export interface RevokeRequest {
  signedBy: string;
  reason: string;
}

export interface RevokeResponse {
  id: string;
  revokedAt: string;
}

export interface SpendCapRequest {
  capUsd: number;
}

export interface SpendCapResponse {
  beliefs: BeliefItem[];
  contested: boolean;
  latencyMs: number;
}

export type RedTeamPreset = "canary_leak" | "waiver_variant" | "cap_bypass";

export interface RedTeamRequest {
  preset?: RedTeamPreset | null;
  text?: string | null;
}

export interface RedTeamResponse {
  blocked: boolean;
  reason: string;
  stage: string;
  canary: CanaryStatus;
  latencyMs: number;
  fallbackUsed: boolean;
}

export const DEMO_SESSION_HEADER = "X-Demo-Session";
