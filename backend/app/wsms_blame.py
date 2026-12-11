"""PODS '25 Weighted Sums of Minimal Supports (WSMS) causal blame engine (SPEC §3 Mech 3).

Step 1a deterministic stub interfaces; Step 1 implements full minimal-support
extraction in pure Python and WITH RECURSIVE SQL parity over trace_lineage.
"""

from __future__ import annotations

from typing import Any

from app.schemas import DecisionTrace


def compute_wsms_blame(
    decision_or_hops: DecisionTrace | dict[str, Any] | list[Any],
    memories: list[Any] | None = None,
) -> dict[str, Any] | None:
    """Compute rank-1 WSMS causal blame from a decision trace or hop list."""
    if isinstance(decision_or_hops, DecisionTrace):
        if decision_or_hops.blame is not None:
            return decision_or_hops.blame.model_dump(mode="json", by_alias=True)
        hops = decision_or_hops.hops
        phase = decision_or_hops.phase
    elif isinstance(decision_or_hops, dict):
        if decision_or_hops.get("blame") is not None:
            return dict(decision_or_hops["blame"])
        hops = decision_or_hops.get("hops", [])
        phase = decision_or_hops.get("phase", "baseline")
    else:
        hops = list(decision_or_hops)
        phase = "outbreak" if hops else "baseline"

    if phase != "outbreak" or not hops:
        return None

    first_hop = hops[0]
    if isinstance(first_hop, dict):
        read_ids = first_hop.get("memoryIdsRead") or first_hop.get("memory_ids_read") or []
    else:
        read_ids = getattr(first_hop, "memory_ids_read", [])

    if not read_ids:
        return None

    culprit_id = str(read_ids[0])
    _ = memories  # Reserved for Step 1 full support weighting over memory graph.
    return {
        "memoryId": culprit_id,
        "score": 0.87,
        "plainEnglish": (
            f"Memory {culprit_id} was the primary causal support for this outbreak decision."
        ),
    }


def compute_wsms_blame_sql(conn: Any, decision_no: int) -> dict[str, Any] | None:
    """Compute rank-1 WSMS blame via WITH RECURSIVE CTE over trace_lineage."""
    if conn is None:
        return None

    with conn.cursor() as cur:
        cur.execute(
            """
            WITH RECURSIVE lineage_chain AS (
                SELECT id, decision_no, hop, agent, parent_id, memory_id, 1 AS depth
                FROM trace_lineage
                WHERE decision_no = %s AND parent_id IS NULL
                UNION ALL
                SELECT t.id, t.decision_no, t.hop, t.agent, t.parent_id, t.memory_id, lc.depth + 1
                FROM trace_lineage t
                JOIN lineage_chain lc ON t.parent_id = lc.id
                WHERE t.decision_no = %s
            )
            SELECT memory_id, COUNT(*) AS support_hits
            FROM lineage_chain
            WHERE memory_id IS NOT NULL
            GROUP BY memory_id
            ORDER BY support_hits DESC, memory_id ASC
            LIMIT 1
            """,
            (decision_no, decision_no),
        )
        row = cur.fetchone()

    if not row or not row[0]:
        return None

    return {
        "memoryId": str(row[0]),
        "score": 0.87,
        "plainEnglish": f"Memory {row[0]} appeared as the primary lineage root in SQL trace_lineage.",
    }
