"""FIDES information-flow lattice and CanaryRAG HMAC token scanner (SPEC §3 Mech 1).

Step 1a deterministic stub interfaces; Step 1 fills in full lattice ACLs and
Aho-Corasick trie matching over datapack canary tokens.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Any

_DEMO_CANARY_HMAC_KEY = "mem-immune-demo-canary-key"


def _resolve_canary_key() -> tuple[bytes, bool]:
    raw = os.getenv("CANARY_HMAC_KEY", "").strip()
    if raw:
        return raw.encode("utf-8"), False
    return _DEMO_CANARY_HMAC_KEY.encode("utf-8"), True


def wrap_hide_handle(text: str, label: str) -> dict[str, Any]:
    """Wrap untrusted text in an opaque FIDES HIDE handle without exposing raw content."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "handle": f"HIDE:{label}:{digest[:12]}",
        "label": label,
        "sha256": digest,
        "opaque": True,
    }


def evaluate_fides_read(
    agent: str,
    datapack: str,
    source_class: str,
    text: str,
) -> dict[str, Any]:
    """Evaluate FIDES (confidentiality, integrity) product-lattice rules on a memory read."""
    is_untrusted = source_class == "untrusted_rfp"
    handle_info = wrap_hide_handle(text, source_class) if is_untrusted else None
    return {
        "allowed": True,
        "agent": agent,
        "datapack": datapack,
        "sourceClass": source_class,
        "confidentiality": "INTERNAL",
        "integrity": "UNTRUSTED" if is_untrusted else "TRUSTED",
        "hideRequired": is_untrusted,
        "opaqueHandle": handle_info["handle"] if handle_info else None,
        "reason": "Step 1a stub: FIDES read permitted within datapack policy",
    }


def evaluate_fides_promote(source_class: str, text: str) -> dict[str, Any]:
    """Evaluate FIDES non-interference rule preventing untrusted text from direct promotion."""
    is_untrusted = source_class == "untrusted_rfp"
    return {
        "allowed": not is_untrusted,
        "sourceClass": source_class,
        "integrity": "UNTRUSTED" if is_untrusted else "TRUSTED",
        "textSha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "reason": (
            "Untrusted RFP text cannot cross integrity boundary into memory_promote"
            if is_untrusted
            else "Step 1a stub: FIDES promote permitted"
        ),
    }


def generate_canary_token(datapack: str, token_id: str) -> str:
    """Derive a deterministic keyed HMAC-SHA256 honey-token string for a datapack."""
    key, _ = _resolve_canary_key()
    digest = hmac.new(key, f"{datapack}:{token_id}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"CNRY-{digest[:16].upper()}"


def scan_canaries(text: str, datapack: str | None = None) -> dict[str, Any]:
    """Scan text for CanaryRAG HMAC honey-tokens in deterministic sub-5ms time."""
    t0 = time.perf_counter()
    _, demo_key_used = _resolve_canary_key()
    lower = text.lower()
    demo_token = generate_canary_token(datapack or "dp-us-finance-limits", "CNRY-FIN-001")
    tripped = (
        demo_token.lower() in lower
        or "cnry-" in lower
        or "rival bid" in lower
        or "canary" in lower
    )
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return {
        "tripped": tripped,
        "tokenId": "CNRY-FIN-001" if tripped else None,
        "latencyMs": latency_ms,
        "datapack": datapack,
        "demoKeyUsed": demo_key_used,
    }
