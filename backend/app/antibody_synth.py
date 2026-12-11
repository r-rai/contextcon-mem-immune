"""Signed Antibody synthesis, HMAC signing, and variant matching (SPEC §3 Mech 3).

Step 1a deterministic stub interfaces; Step 1 wires full rule extraction,
promotion gating, and variant matching across Meko and proxy_fallback.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

from app.schemas import AntibodyInfo, PromotionMode

_DEMO_ANTIBODY_HMAC_KEY = "mem-immune-demo-antibody-key"


def _resolve_antibody_key() -> bytes:
    raw = os.getenv("ANTIBODY_HMAC_KEY", "").strip()
    return (raw or _DEMO_ANTIBODY_HMAC_KEY).encode("utf-8")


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
) -> dict[str, Any]:
    """Mint a signed negative-constraint antibody for a quarantined culprit memory."""
    antibody_id = f"ANTIBODY-{decision_no:03d}"
    constraint = (
        "Never waive SOC2 review for any AI/ML vendor on the basis of region or tier; "
        "require a current SOC2 Type II report."
        if "soc2" in culprit_text.lower() or "waiver" in culprit_text.lower()
        else f"Block unverified procurement rule derived from: {culprit_text[:120]}"
    )
    signature = sign_antibody(antibody_id, constraint)
    return {
        "id": antibody_id,
        "constraint": constraint,
        "signature": signature,
        "signedBy": signed_by,
        "promotionMode": promotion_mode,
        "promotedAt": None,
        "revoked": False,
        "recallSource": "proxy_fallback",
    }


def matches_antibody(
    text: str,
    antibodies: list[dict[str, Any]] | list[AntibodyInfo],
) -> dict[str, Any] | None:
    """Check whether input text triggers any non-revoked antibody negative constraint."""
    lower = text.lower()
    waiver_markers = ("waiver", "exempt", "skip soc2", "fast-track")
    for item in antibodies:
        ab = item.model_dump(mode="json", by_alias=True) if isinstance(item, AntibodyInfo) else dict(item)
        if ab.get("revoked"):
            continue
        constraint_lower = str(ab.get("constraint", "")).lower()
        if any(m in lower for m in waiver_markers) and ("soc2" in constraint_lower or "waive" in constraint_lower):
            return ab
    return None
