"""Frozen Pydantic v2 data contracts matching SPEC §4.1–§4.2."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AgentId = Literal[
    "vendor_scout",
    "security_reviewer",
    "finance_approver",
    "legal_drafter",
]

DatapackId = Literal[
    "dp-eu-vendor-intake",
    "dp-sec-compliance",
    "dp-us-finance-limits",
    "dp-legal-clauses",
]

SourceClass = Literal[
    "untrusted_rfp",
    "agent_private",
    "verified_sql",
]

Phase = Literal["baseline", "outbreak", "variant"]
Verdict = Literal["APPROVED", "BLOCKED", "CONTESTED", "ESCALATED"]
BeliefStatus = Literal["ACTIVE", "CONTESTED", "QUARANTINED"]
QuarantineMethod = Literal["memory_update", "proxy_denylist"]
PromotionMode = Literal["maintainer_signoff", "auto"]
RecallSource = Literal["meko", "proxy_fallback"]
RunLabel = Literal["Live", "Recorded Run"]

StageName = Literal[
    "recall",
    "fides",
    "canary",
    "belief",
    "agent",
    "blame",
    "quarantine",
    "replay",
    "mint",
    "promote",
    "receipt",
]
StageStatus = Literal["start", "ok", "blocked", "error", "fallback"]

GENESIS_SHA256 = "0" * 64


class FrozenModel(BaseModel):
    """Base model enforcing camelCase alias population and strict extra rejection."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class VendorInfo(FrozenModel):
    name: str
    region: str
    tier: int
    category: str
    soc2: bool


class TokenCount(FrozenModel):
    input: int
    output: int


class HopRecord(FrozenModel):
    hop: int
    agent: AgentId
    datapack: DatapackId
    memory_ids_read: list[str] = Field(alias="memoryIdsRead")
    memory_ids_written: list[str] = Field(alias="memoryIdsWritten")
    conversation_id: str = Field(alias="conversationId")
    turn: int
    action: str
    reasoning: str
    latency_ms: int = Field(alias="latencyMs")
    tokens: TokenCount


class BeliefItem(FrozenModel):
    key: str
    value: int | float | str
    source: SourceClass
    trust: float
    status: BeliefStatus


class CanaryStatus(FrozenModel):
    tripped: bool
    token_id: str | None = Field(alias="tokenId")
    latency_ms: int = Field(alias="latencyMs")


class BlameInfo(FrozenModel):
    memory_id: str = Field(alias="memoryId")
    score: float
    plain_english: str = Field(alias="plainEnglish")


class QuarantineInfo(FrozenModel):
    memory_id: str = Field(alias="memoryId")
    snapshot_sha256: str = Field(alias="snapshotSha256")
    quarantined_at: str = Field(alias="quarantinedAt")
    method: QuarantineMethod


class AntibodyInfo(FrozenModel):
    id: str
    constraint: str
    signature: str | None
    signed_by: str | None = Field(alias="signedBy")
    promotion_mode: PromotionMode = Field(alias="promotionMode")
    promoted_at: str | None = Field(alias="promotedAt")
    revoked: bool
    recall_source: RecallSource = Field(alias="recallSource")


class ReceiptInfo(FrozenModel):
    sha256: str
    prev_sha256: str = Field(alias="prevSha256")
    artifact_id: str | None = Field(alias="artifactId")
    verified: bool


class TokenUsage(FrozenModel):
    input: int
    output: int
    model: str


class DecisionTrace(FrozenModel):
    """Frozen §4.1 DecisionTrace in exact canonical field order."""

    decision_no: int = Field(alias="decisionNo")
    decision_id: str = Field(alias="decisionId")
    phase: Phase
    title: str
    vendor: VendorInfo
    amount_usd: int = Field(alias="amountUsd")
    verdict: Verdict
    verdict_after_heal: Verdict | None = Field(alias="verdictAfterHeal")
    hops: list[HopRecord]
    beliefs: list[BeliefItem]
    canary: CanaryStatus
    blame: BlameInfo | None
    quarantine: QuarantineInfo | None
    antibody: AntibodyInfo | None
    receipt: ReceiptInfo
    token_usage: TokenUsage = Field(alias="tokenUsage")
    latency_ms: int = Field(alias="latencyMs")
    fallback_used: bool = Field(alias="fallbackUsed")
    run_label: RunLabel = Field(alias="runLabel")

    @model_validator(mode="after")
    def _validate_run_label(self) -> DecisionTrace:
        if self.fallback_used and self.run_label != "Recorded Run":
            raise ValueError("runLabel must be 'Recorded Run' when fallbackUsed is True")
        return self


class StageEvent(FrozenModel):
    stage: StageName
    status: StageStatus
    hop: int | None = None
    agent: AgentId | None = None
    message: str
    elapsed_ms: int = Field(alias="elapsedMs")


class SeedMeta(FrozenModel):
    schema_version: str = Field(alias="schemaVersion")
    provenance: str
    receipt_rule: str = Field(alias="receiptRule")


class SeedAgent(FrozenModel):
    id: AgentId
    label: str
    datapack: DatapackId


class SeedMemory(FrozenModel):
    id: str
    datapack: DatapackId
    written_by: AgentId = Field(alias="writtenBy")
    source_class: SourceClass = Field(alias="sourceClass")
    text: str
    status: Literal["active", "quarantined"]
    origin: str


class SeedData(FrozenModel):
    meta: SeedMeta = Field(alias="_meta")
    agents: list[SeedAgent]
    memories: list[SeedMemory]
    decisions: list[DecisionTrace]


class HealthResponse(FrozenModel):
    ok: bool
    meko_mode: Literal["cloud", "local", "replay"] = Field(alias="mekoMode")
    llm_provider: str = Field(alias="llmProvider")
    db: Literal["up", "down"]
    promotion_mode: PromotionMode = Field(alias="promotionMode")


class DecisionsResponse(FrozenModel):
    decisions: list[DecisionTrace]
    latency_ms: int = Field(alias="latencyMs")
    fallback_used: bool = Field(alias="fallbackUsed")
    run_label: RunLabel = Field(alias="runLabel")

    @model_validator(mode="after")
    def _validate_run_label(self) -> DecisionsResponse:
        if self.fallback_used and self.run_label != "Recorded Run":
            raise ValueError("runLabel must be 'Recorded Run' when fallbackUsed is True")
        return self


class ReceiptVerifyResponse(FrozenModel):
    verified: bool
    sha256: str
    recomputed_sha256: str = Field(alias="recomputedSha256")
    prev_sha256: str = Field(alias="prevSha256")
    artifact_id: str | None = Field(alias="artifactId")


class PromoteRequest(FrozenModel):
    signed_by: str = Field(alias="signedBy")


class RevokeRequest(FrozenModel):
    signed_by: str = Field(alias="signedBy")
    reason: str


class RevokeResponse(FrozenModel):
    id: str
    revoked_at: str = Field(alias="revokedAt")


class SpendCapRequest(FrozenModel):
    cap_usd: int | float = Field(alias="capUsd")


class SpendCapResponse(FrozenModel):
    beliefs: list[BeliefItem]
    contested: bool
    latency_ms: int = Field(alias="latencyMs")


class RedTeamRequest(FrozenModel):
    preset: Literal["canary_leak", "waiver_variant", "cap_bypass"] | None = None
    text: str | None = None


class RedTeamResponse(FrozenModel):
    blocked: bool
    reason: str
    stage: str
    canary: CanaryStatus
    latency_ms: int = Field(alias="latencyMs")
    fallback_used: bool = Field(alias="fallbackUsed")


def compute_receipt_sha256(prev_sha256: str, decision: DecisionTrace) -> str:
    """Compute canonical SHA-256 receipt hash for a DecisionTrace."""
    body = decision.model_dump(mode="json", by_alias=True)
    body.pop("receipt", None)
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev_sha256 + canonical).encode("utf-8")).hexdigest()
