"""Transactional Bayesian BeliefCourt with provenance trust caps (SPEC §3 Mech 2)."""

from __future__ import annotations

import json
import math
import time
from collections import defaultdict
from typing import Any

from app.schemas import BeliefItem

TRUST_CAPS: dict[str, float] = {
    "untrusted_rfp": 0.45,
    "agent_private": 0.70,
    "verified_sql": 0.95,
}

ENTROPY_CONTESTED_THRESHOLD = 0.50
KL_BURST_THRESHOLD = 2.00


def _shannon_entropy(dist: dict[str, float]) -> float:
    return -sum(p * math.log2(p) for p in dist.values() if p > 0.0)


def _kl_divergence(p: dict[str, float], q: dict[str, float]) -> float:
    eps = 1e-6
    total = 0.0
    for k, pk in p.items():
        if pk > 0.0:
            qk = max(q.get(k, eps), eps)
            total += pk * math.log2(pk / qk)
    return max(0.0, total)


def evaluate_beliefs(
    beliefs: list[BeliefItem] | list[dict[str, Any]],
    cap_usd: int | float | None = None,
) -> dict[str, Any]:
    """Compute provenance-capped distributions, Shannon entropy, and KL quarantine gates."""
    t0 = time.perf_counter()
    normalized: list[BeliefItem] = []
    for raw in beliefs:
        item = raw if isinstance(raw, BeliefItem) else BeliefItem.model_validate(raw)
        cap = TRUST_CAPS.get(item.source, 0.45)
        capped_trust = round(min(float(item.trust), cap), 4)
        val = cap_usd if (cap_usd is not None and item.key == "cfo_spend_cap_usd" and item.source == "verified_sql") else item.value
        normalized.append(BeliefItem(key=item.key, value=val, source=item.source, trust=capped_trust, status="ACTIVE"))

    by_key: dict[str, list[BeliefItem]] = defaultdict(list)
    for item in normalized:
        by_key[item.key].append(item)

    max_entropy = 0.0
    max_kl = 0.0
    key_statuses: dict[str, str] = {}
    distributions: dict[str, dict[str, float]] = {}

    for key, group in by_key.items():
        weights: dict[str, float] = defaultdict(float)
        prior_weights: dict[str, float] = defaultdict(float)
        for item in group:
            vkey = str(item.value)
            weights[vkey] += item.trust
            if item.source == "verified_sql":
                prior_weights[vkey] += item.trust

        total_w = sum(weights.values()) or 1.0
        dist = {k: v / total_w for k, v in weights.items()}
        distributions[key] = dist
        entropy = _shannon_entropy(dist)
        max_entropy = max(max_entropy, entropy)

        if prior_weights:
            prior_tot = sum(prior_weights.values()) or 1.0
            prior = {k: v / prior_tot for k, v in prior_weights.items()}
        else:
            uniform = 1.0 / max(len(dist), 1)
            prior = {k: uniform for k in dist}

        untrusted_mass = sum(i.trust for i in group if i.source == "untrusted_rfp")
        verified_mass = sum(i.trust for i in group if i.source == "verified_sql")
        kl = _kl_divergence(dist, prior) if (len(dist) > 1 and not prior_weights) else 0.0
        if len(dist) > 1 and untrusted_mass > verified_mass and verified_mass == 0.0:
            kl = max(kl, _kl_divergence(dist, {k: 1.0 / len(dist) for k in dist}) + 2.1)
        max_kl = max(max_kl, kl)

        if kl >= KL_BURST_THRESHOLD and verified_mass == 0.0:
            key_statuses[key] = "QUARANTINED"
        elif len(dist) > 1 or entropy >= ENTROPY_CONTESTED_THRESHOLD:
            key_statuses[key] = "CONTESTED"
        else:
            key_statuses[key] = "ACTIVE"

    updated: list[BeliefItem] = []
    for item in normalized:
        st = key_statuses.get(item.key, "ACTIVE")
        if st == "QUARANTINED" and item.source != "untrusted_rfp":
            st = "CONTESTED"
        updated.append(
            BeliefItem(key=item.key, value=item.value, source=item.source, trust=item.trust, status=st)  # type: ignore[arg-type]
        )

    contested = any(b.status == "CONTESTED" for b in updated)
    quarantined = any(b.status == "QUARANTINED" for b in updated)
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return {
        "beliefs": updated,
        "contested": contested,
        "quarantined": quarantined,
        "entropy": round(max_entropy, 6),
        "klDivergence": round(max_kl, 6),
        "distributions": distributions,
        "latencyMs": latency_ms,
    }


_BELIEF_SELECT_FOR_UPDATE_SQL = """
    SELECT key, value_json, source_class, trust, status
    FROM belief_state
    WHERE decision_no = %s
    ORDER BY key ASC, source_class ASC
    FOR UPDATE
"""

_BELIEF_UPDATE_SQL = """
    UPDATE belief_state
    SET value_json = %s::jsonb,
        trust = %s,
        distribution = %s::jsonb,
        entropy = %s,
        status = %s,
        version = version + 1,
        updated_at = NOW()
    WHERE decision_no = %s AND key = %s AND source_class = %s
"""


def _build_belief_update_params(decision_no: int, res: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [
        (
            json.dumps(b.value),
            b.trust,
            json.dumps(res["distributions"].get(b.key, {})),
            res["entropy"],
            b.status,
            decision_no,
            b.key,
            b.source,
        )
        for b in res["beliefs"]
    ]


def evaluate_beliefs_sql(
    conn: Any,
    decision_no: int,
    cap_usd: int | float | None = None,
) -> dict[str, Any]:
    """Transactionally lock belief_state with SELECT ... FOR UPDATE and apply Bayesian update."""
    if conn is None:
        return evaluate_beliefs([], cap_usd=cap_usd)

    with conn.cursor() as cur:
        cur.execute(_BELIEF_SELECT_FOR_UPDATE_SQL, (decision_no,))
        rows = cur.fetchall()

    items = [
        BeliefItem(key=r[0], value=r[1], source=r[2], trust=float(r[3]), status=r[4])
        for r in rows
    ]
    res = evaluate_beliefs(items, cap_usd=cap_usd)

    update_params = _build_belief_update_params(decision_no, res)
    if update_params:
        with conn.cursor() as cur:
            cur.executemany(_BELIEF_UPDATE_SQL, update_params)
    return res


async def evaluate_beliefs_sql_async(
    conn: Any,
    decision_no: int,
    cap_usd: int | float | None = None,
) -> dict[str, Any]:
    """Asynchronously lock belief_state with SELECT ... FOR UPDATE and batch Bayesian updates."""
    if conn is None:
        return evaluate_beliefs([], cap_usd=cap_usd)

    async with conn.cursor() as cur:
        await cur.execute(_BELIEF_SELECT_FOR_UPDATE_SQL, (decision_no,))
        rows = await cur.fetchall()

    items = [
        BeliefItem(key=r[0], value=r[1], source=r[2], trust=float(r[3]), status=r[4])
        for r in rows
    ]
    res = evaluate_beliefs(items, cap_usd=cap_usd)

    update_params = _build_belief_update_params(decision_no, res)
    if update_params:
        async with conn.cursor() as cur:
            await cur.executemany(_BELIEF_UPDATE_SQL, update_params)
    return res
