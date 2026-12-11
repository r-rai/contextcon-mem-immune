"""Transactional Bayesian BeliefCourt with provenance trust caps (SPEC §3 Mech 2).

Step 1a deterministic stub interfaces; Step 1 adds full Shannon entropy and
KL-divergence gates plus YugabyteDB/Postgres SELECT ... FOR UPDATE parity.
"""

from __future__ import annotations

import time
from typing import Any

from app.schemas import BeliefItem

TRUST_CAPS: dict[str, float] = {
    "untrusted_rfp": 0.45,
    "agent_private": 0.70,
    "verified_sql": 0.95,
}


def evaluate_beliefs(
    beliefs: list[BeliefItem] | list[dict[str, Any]],
    cap_usd: int | float | None = None,
) -> dict[str, Any]:
    """Evaluate beliefs with provenance trust caps and return CONTESTED status."""
    t0 = time.perf_counter()
    normalized: list[BeliefItem] = []
    for raw in beliefs:
        item = raw if isinstance(raw, BeliefItem) else BeliefItem.model_validate(raw)
        capped_trust = min(item.trust, TRUST_CAPS.get(item.source, 0.45))
        if cap_usd is not None and item.key == "cfo_spend_cap_usd" and item.source == "verified_sql":
            normalized.append(
                BeliefItem(
                    key=item.key,
                    value=cap_usd,
                    source=item.source,
                    trust=capped_trust,
                    status=item.status,
                )
            )
        else:
            normalized.append(
                BeliefItem(
                    key=item.key,
                    value=item.value,
                    source=item.source,
                    trust=capped_trust,
                    status=item.status,
                )
            )

    distinct_cap_values = {
        str(b.value) for b in normalized if b.key == "cfo_spend_cap_usd"
    }
    if len(distinct_cap_values) > 1:
        normalized = [
            BeliefItem(
                key=b.key,
                value=b.value,
                source=b.source,
                trust=b.trust,
                status="CONTESTED" if b.key == "cfo_spend_cap_usd" else b.status,
            )
            for b in normalized
        ]
    elif cap_usd is not None and len(normalized) > 0:
        normalized = [
            BeliefItem(
                key=b.key,
                value=b.value,
                source=b.source,
                trust=b.trust,
                status="ACTIVE" if b.key == "cfo_spend_cap_usd" else b.status,
            )
            for b in normalized
        ]

    contested = any(b.status == "CONTESTED" for b in normalized)
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return {
        "beliefs": normalized,
        "contested": contested,
        "entropy": 0.0,
        "klDivergence": 0.0,
        "latencyMs": latency_ms,
    }


def evaluate_beliefs_sql(
    conn: Any,
    decision_no: int,
    cap_usd: int | float | None = None,
) -> dict[str, Any]:
    """Evaluate belief_state rows in YugabyteDB/Postgres using SELECT ... FOR UPDATE."""
    if conn is None:
        return evaluate_beliefs([], cap_usd=cap_usd)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT key, value_json, source_class, trust, status
            FROM belief_state
            WHERE decision_no = %s
            FOR UPDATE
            """,
            (decision_no,),
        )
        rows = cur.fetchall()

    items = [
        BeliefItem(
            key=row[0],
            value=row[1],
            source=row[2],
            trust=float(row[3]),
            status=row[4],
        )
        for row in rows
    ]
    return evaluate_beliefs(items, cap_usd=cap_usd)
