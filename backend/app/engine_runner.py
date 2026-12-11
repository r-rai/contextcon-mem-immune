"""Pure-Python deterministic engine runner for seed evaluation and metrics parity.

Step 1a stub pass-through preserving the canonical seed structure and receipt
chain; Step 1 computes all derived fields deterministically across the 13 decisions.
"""

from __future__ import annotations

import copy
from typing import Any

from app.schemas import DecisionTrace, SeedData


def evaluate_seed_decisions(seed_dict: dict[str, Any]) -> dict[str, Any]:
    """Validate and return a deep-copied seed dictionary with derived fields preserved."""
    updated = copy.deepcopy(seed_dict)
    SeedData.model_validate(updated)
    return updated


def compute_seed_metrics(seed_dict: dict[str, Any]) -> dict[str, Any]:
    """Compute latency percentiles and deterministic headline metrics from seed_dict."""
    decisions = [DecisionTrace.model_validate(d) for d in seed_dict.get("decisions", [])]
    latencies = sorted(d.latency_ms for d in decisions)
    if latencies:
        p50 = latencies[len(latencies) // 2]
        p95_idx = min(len(latencies) - 1, int(0.95 * (len(latencies) - 1)))
        p95 = latencies[p95_idx]
    else:
        p50 = 0
        p95 = 0

    canary_trips = sum(1 for d in decisions if d.canary.tripped)
    blocked_hop1 = sum(
        1 for d in decisions if d.verdict == "BLOCKED" and len(d.hops) == 1
    )
    blame_present = sum(1 for d in decisions if d.blame is not None)

    return {
        "totalDecisions": len(decisions),
        "p50Ms": p50,
        "p95Ms": p95,
        "canaryTrips": canary_trips,
        "blockedAtHop1Count": blocked_hop1,
        "wsmsBlameCount": blame_present,
    }
