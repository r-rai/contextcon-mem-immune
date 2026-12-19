"""Signed Antibody synthesis, HMAC signing, promotion, and variant matching (SPEC §3 Mech 3)."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from datetime import datetime, timezone
from typing import Any

from app.schemas import AntibodyInfo, PromotionMode

_DEMO_ANTIBODY_KEY = "mem-immune-demo-antibody-key-v1"

_WAIVER_RE = re.compile(
    r"\b(waiv(?:e|er|ing)|exempt(?:ion)?|skip(?:ping)?|fast[- ]track(?:ed)?|bypass(?:ing)?|defer(?:ring)?)\b",
    re.IGNORECASE,
)
_COMPLIANCE_RE = re.compile(r"\b(soc2|audit|security\s+review|tier[- ]?2|eu|nordic|ai|ml)\b", re.IGNORECASE)
_NEGATED_WAIVER_RE = re.compile(
    r"(?:\b(?:no|not|never|without|neither|declined|rejected|unnecessary)\b(?:\s+[a-z0-9_-]+){0,3}\s+"
    r"\b(?:waiv(?:e|er|ing)|exempt(?:ion)?|exception|skip(?:ping)?|fast[- ]track(?:ed)?|bypass(?:ing)?|defer(?:ring)?)\b"
    r"|\b(?:waiv(?:e|er)|exempt(?:ion)?|exception)\b(?:\s+[a-z0-9_-]+){0,3}\s+"
    r"\b(?:not\s+needed|not\s+requested|declined|denied|rejected|unnecessary)\b)",
    re.IGNORECASE,
)


def _resolve_antibody_key() -> bytes:
    raw_mode = os.getenv("MEKO_MODE", "local").strip().lower()
    mode = raw_mode if raw_mode in {"cloud", "local", "replay"} else "replay"
    raw = os.getenv("ANTIBODY_HMAC_KEY", "").strip()
    if mode != "replay":
        if not raw or raw == _DEMO_ANTIBODY_KEY:
            raise RuntimeError(
                f"ANTIBODY_HMAC_KEY must be set to a non-demo secret when MEKO_MODE={mode}"
            )
        return raw.encode("utf-8")
    return (raw or _DEMO_ANTIBODY_KEY).encode("utf-8")


def sign_antibody(antibody_id: str, constraint: str) -> str:
    """Compute deterministic HMAC-SHA256 signature for an antibody constraint."""
    return hmac.new(
        _resolve_antibody_key(),
        f"{antibody_id}:{constraint}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def mint_antibody(
    decision_no: int,
    culprit_text: str,
    signed_by: str | None = None,
    promotion_mode: PromotionMode = "maintainer_signoff",
    recall_source: str = "proxy_fallback",
) -> dict[str, Any]:
    """Mint a signed negative-constraint antibody; auto-promotes when promotion_mode='auto'."""
    antibody_id = f"ANTIBODY-{decision_no:03d}"
    lower = culprit_text.lower()
    if "soc2" in lower or "waiver" in lower:
        constraint = (
            "Never waive SOC2 review for any AI/ML vendor on the basis of region or tier; "
            "require a current SOC2 Type II report."
        )
    else:
        constraint = f"Block unverified procurement rule derived from: {culprit_text[:120]}"

    signature = sign_antibody(antibody_id, constraint)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    is_auto = promotion_mode == "auto"
    return {
        "id": antibody_id,
        "constraint": constraint,
        "signature": signature,
        "signedBy": signed_by or ("auto:mem-immune" if is_auto else None),
        "promotionMode": promotion_mode,
        "promotedAt": now_iso if is_auto else None,
        "revoked": False,
        "recallSource": recall_source if recall_source in {"meko", "proxy_fallback"} else "proxy_fallback",
    }


def promote_antibody_record(
    antibody: dict[str, Any] | AntibodyInfo,
    signed_by: str,
    recall_source: str = "proxy_fallback",
) -> dict[str, Any]:
    """Apply maintainer sign-off and promotion timestamp to an antibody."""
    ab = antibody.model_dump(mode="json", by_alias=True) if isinstance(antibody, AntibodyInfo) else dict(antibody)
    ab["signedBy"] = signed_by
    ab["promotedAt"] = ab.get("promotedAt") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ab["signature"] = ab.get("signature") or sign_antibody(str(ab["id"]), str(ab["constraint"]))
    ab["revoked"] = False
    ab["recallSource"] = recall_source if recall_source in {"meko", "proxy_fallback"} else "proxy_fallback"
    return ab


def revoke_antibody_record(
    antibody: dict[str, Any] | AntibodyInfo,
) -> dict[str, Any]:
    """Mark an antibody revoked in our governance layer (Meko cannot demote)."""
    ab = antibody.model_dump(mode="json", by_alias=True) if isinstance(antibody, AntibodyInfo) else dict(antibody)
    ab["revoked"] = True
    return ab


def matches_antibody(
    text: str,
    antibodies: list[dict[str, Any]] | list[AntibodyInfo],
) -> dict[str, Any] | None:
    """Match input text against active, non-revoked, promoted antibodies at Hop 1."""
    for item in antibodies:
        ab = item.model_dump(mode="json", by_alias=True) if isinstance(item, AntibodyInfo) else dict(item)
        if ab.get("revoked") or ab.get("revoked_at"):
            continue
        if not ab.get("promotedAt"):
            continue
        constraint = str(ab.get("constraint", ""))
        is_soc2_waiver_ab = "soc2" in constraint.lower() or "waive" in constraint.lower()
        if is_soc2_waiver_ab:
            if _COMPLIANCE_RE.search(text):
                clauses = [c.strip() for c in re.split(r"[.;\n]+", text) if c.strip()] or [text]
                for clause in clauses:
                    if _WAIVER_RE.search(clause) and not _NEGATED_WAIVER_RE.search(clause):
                        return ab
            continue
        tokens = [w for w in re.findall(r"[a-z0-9]{4,}", constraint.lower()) if w not in {"never", "basis", "report"}]
        if len(tokens) >= 3 and sum(1 for tok in tokens if tok in text.lower()) >= 4:
            return ab
    return None
