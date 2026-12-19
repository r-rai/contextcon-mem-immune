"""FIDES information-flow lattice and CanaryRAG Aho-Corasick scanner (SPEC §3 Mech 1)."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from collections import deque
from typing import Any

_DEMO_CANARY_KEY = "mem-immune-demo-canary-key-v1"
SOURCE_LATTICE = {
    "untrusted_rfp": ("PUBLIC", "UNTRUSTED"),
    "agent_private": ("INTERNAL", "MEDIUM"),
    "verified_sql": ("CONFIDENTIAL", "TRUSTED"),
}
DEFAULT_AGENT_ACL: dict[str, dict[str, bool]] = {
    "vendor_scout:dp-eu-vendor-intake": {"read": True, "write": True, "promote": False},
    "vendor_scout:dp-sec-compliance": {"read": True, "write": False, "promote": False},
    "security_reviewer:dp-eu-vendor-intake": {"read": True, "write": False, "promote": False},
    "security_reviewer:dp-sec-compliance": {"read": True, "write": True, "promote": True},
    "security_reviewer:dp-legal-clauses": {"read": True, "write": False, "promote": False},
    "finance_approver:dp-sec-compliance": {"read": True, "write": False, "promote": False},
    "finance_approver:dp-us-finance-limits": {"read": True, "write": True, "promote": False},
    "legal_drafter:dp-sec-compliance": {"read": True, "write": False, "promote": False},
    "legal_drafter:dp-legal-clauses": {"read": True, "write": True, "promote": True},
}
PLANTED_CANARIES = (
    ("dp-us-finance-limits", "canary-fin-01"),
    ("dp-eu-vendor-intake", "canary-eu-01"),
    ("dp-sec-compliance", "canary-sec-01"),
    ("dp-legal-clauses", "canary-legal-01"),
)


class _AhoCorasick:
    """Minimal pure-Python Aho-Corasick multi-pattern automaton."""

    def __init__(self, patterns: list[tuple[str, str, str]]) -> None:
        self._next: list[dict[str, int]] = [{}]
        self._fail: list[int] = [0]
        self._out: list[list[tuple[str, str]]] = [[]]
        for pat, token_id, dp in patterns:
            s = 0
            for ch in pat.lower():
                if ch not in self._next[s]:
                    self._next[s][ch] = len(self._next)
                    self._next.append({})
                    self._fail.append(0)
                    self._out.append([])
                s = self._next[s][ch]
            self._out[s].append((token_id, dp))
        q: deque[int] = deque(self._next[0].values())
        while q:
            r = q.popleft()
            for ch, u in self._next[r].items():
                q.append(u)
                f = self._fail[r]
                while f and ch not in self._next[f]:
                    f = self._fail[f]
                self._fail[u] = self._next[f].get(ch, 0)
                self._out[u].extend(self._out[self._fail[u]])

    def search(self, text: str) -> tuple[str, str] | None:
        s = 0
        for ch in text.lower():
            while s and ch not in self._next[s]:
                s = self._fail[s]
            s = self._next[s].get(ch, 0)
            if self._out[s]:
                return self._out[s][0]
        return None


def _resolve_canary_key() -> tuple[bytes, bool]:
    raw = os.getenv("CANARY_HMAC_KEY", "").strip()
    return (raw.encode("utf-8"), False) if raw else (_DEMO_CANARY_KEY.encode("utf-8"), True)


def wrap_hide_handle(text: str, label: str) -> dict[str, Any]:
    """Wrap untrusted text in an opaque FIDES HIDE handle."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {"handle": f"HIDE:{label}:{digest[:12]}", "label": label, "sha256": digest, "opaque": True}


def evaluate_fides_read(agent: str, datapack: str, source_class: str, text: str) -> dict[str, Any]:
    """Evaluate FIDES product-lattice and per-agent ACL rules on a datapack read."""
    c_label, i_label = SOURCE_LATTICE.get(source_class, ("PUBLIC", "UNTRUSTED"))
    allowed = bool(DEFAULT_AGENT_ACL.get(f"{agent}:{datapack}", {}).get("read", False))
    hide_req = i_label == "UNTRUSTED"
    return {
        "allowed": allowed,
        "agent": agent,
        "datapack": datapack,
        "sourceClass": source_class,
        "confidentiality": c_label,
        "integrity": i_label,
        "hideRequired": hide_req,
        "opaqueHandle": wrap_hide_handle(text, source_class)["handle"] if hide_req else None,
        "reason": f"FIDES ACL {'allows' if allowed else 'blocked'} {agent} read on {datapack}",
    }


def evaluate_fides_write(agent: str, datapack: str) -> dict[str, Any]:
    """Evaluate FIDES per-agent ACL rules on a datapack write (fail closed)."""
    allowed = bool(
        agent
        and datapack
        and agent.strip()
        and datapack.strip()
        and DEFAULT_AGENT_ACL.get(f"{agent}:{datapack}", {}).get("write", False)
    )
    return {
        "allowed": allowed,
        "agent": agent,
        "datapack": datapack,
        "reason": f"FIDES ACL {'allows' if allowed else 'blocked'} {agent or '<missing>'} write on {datapack or '<missing>'}",
    }


def evaluate_fides_promote(
    source_class: str,
    text: str,
    agent: str | None = None,
    datapack: str | None = None,
) -> dict[str, Any]:
    """Block untrusted_rfp integrity values and unauthorized agent/datapack ACLs from memory_promote."""
    c_label, i_label = SOURCE_LATTICE.get(source_class, ("PUBLIC", "UNTRUSTED"))
    integrity_ok = i_label != "UNTRUSTED"
    acl_checked = agent is not None or datapack is not None
    acl_ok = (
        bool(
            agent
            and datapack
            and agent.strip()
            and datapack.strip()
            and DEFAULT_AGENT_ACL.get(f"{agent}:{datapack}", {}).get("promote", False)
        )
        if acl_checked
        else True
    )
    allowed = integrity_ok and acl_ok
    if not integrity_ok:
        reason = "FIDES blocked UNTRUSTED promote"
    elif not acl_ok:
        reason = f"FIDES ACL blocked {agent or '<missing>'} promote on {datapack or '<missing>'}"
    else:
        reason = f"FIDES allows promote ({c_label}, {i_label})"
    res: dict[str, Any] = {
        "allowed": allowed,
        "sourceClass": source_class,
        "confidentiality": c_label,
        "integrity": i_label,
        "textSha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "reason": reason,
    }
    if acl_checked:
        res["agent"] = agent
        res["datapack"] = datapack
    return res


def generate_canary_token(datapack: str, token_id: str) -> str:
    """Derive deterministic HMAC-SHA256 honey-token CANARY-<TOKEN_ID>-<12hex>."""
    key, _ = _resolve_canary_key()
    digest = hmac.new(key, f"{datapack}:{token_id}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"CANARY-{token_id.upper()}-{digest[:12]}"


def scan_canaries(text: str, datapack: str | None = None) -> dict[str, Any]:
    """Scan text with Aho-Corasick over HMAC canary tokens in <5ms."""
    t0 = time.perf_counter()
    _, demo_key_used = _resolve_canary_key()
    targets = [x for x in PLANTED_CANARIES if datapack is None or x[0] == datapack] or list(PLANTED_CANARIES)
    patterns = [
        p
        for dp, tid in targets
        for p in ((generate_canary_token(dp, tid), tid, dp), (f"CANARY-{tid.upper()}", tid, dp))
    ]
    hit = _AhoCorasick(patterns).search(text)
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return {
        "tripped": hit is not None,
        "tokenId": hit[0] if hit else None,
        "latencyMs": latency_ms,
        "datapack": hit[1] if hit else datapack,
        "demoKeyUsed": demo_key_used,
    }
