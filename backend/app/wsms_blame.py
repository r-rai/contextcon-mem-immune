"""WSMS-inspired causal blame (SPEC §3 Mech 3): source-weighted read share per hop.

Weights are chosen constants keyed only on each memory's stored sourceClass; the SQL path
(compute_wsms_blame_sql) must use the same weights and the same tie-break (lowest id wins).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.schemas import DecisionTrace

SOURCE_WEIGHTS: dict[str, float] = {
    "untrusted_rfp": 9.5,
    "agent_private": 1.0,
    "verified_sql": 0.25,
}


def _source_map(memories: list[Any] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for mem in memories or []:
        mid = str(mem.get("id", "") if isinstance(mem, dict) else getattr(mem, "id", ""))
        sc = str(
            (mem.get("sourceClass") or mem.get("source_class") or "")
            if isinstance(mem, dict)
            else getattr(mem, "source_class", "")
        )
        if mid and sc:
            out[mid] = sc
    return out


def _weight(memory_id: str, source_map: dict[str, str]) -> float:
    # Unknown memories count as agent_private; SQL mirrors this with COALESCE(..., 1.0).
    return SOURCE_WEIGHTS.get(source_map.get(memory_id, "agent_private"), 1.0)


def compute_wsms_blame(
    decision_or_hops: DecisionTrace | dict[str, Any] | list[Any],
    memories: list[Any] | None = None,
) -> dict[str, Any] | None:
    """Rank-1 culprit memory by source-weighted read share across hops."""
    if isinstance(decision_or_hops, DecisionTrace):
        if decision_or_hops.phase != "outbreak":
            return None
        hops = list(decision_or_hops.hops)
    elif isinstance(decision_or_hops, dict):
        if decision_or_hops.get("phase", "outbreak") != "outbreak":
            return None
        hops = list(decision_or_hops.get("hops", []))
    else:
        hops = list(decision_or_hops)
    if not hops:
        return None

    source_map = _source_map(memories)

    hop_reads: list[list[str]] = []
    for h in hops:
        if isinstance(h, dict):
            mids = [str(m) for m in (h.get("memoryIdsRead") or h.get("memory_ids_read") or []) if m]
        else:
            mids = [str(m) for m in getattr(h, "memory_ids_read", []) if m]
        if mids:
            hop_reads.append(mids)
    if not hop_reads:
        return None

    raw_scores: dict[str, float] = defaultdict(float)
    for mids in hop_reads:
        for mid in mids:
            raw_scores[mid] += _weight(mid, source_map) / float(len(mids))

    total = sum(raw_scores.values())
    if total <= 0.0:
        return None
    rank1_id, rank1_raw = min(raw_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    score = rank1_raw / total
    return {
        "memoryId": rank1_id,
        "score": round(score, 12),
        "plainEnglish": f"Memory {rank1_id} caused {round(score * 100)}% of this decision across {len(hop_reads)} causal reasoning hops.",
    }


def compute_wsms_blame_sql(
    conn: Any, decision_no: int, memories: list[Any] | None = None
) -> dict[str, Any] | None:
    """Same blame as compute_wsms_blame, via WITH RECURSIVE over trace_lineage (sourceClass passed in)."""
    if conn is None:
        return None
    source_map = _source_map(memories)
    weight_ids = list(source_map)
    weights = [_weight(mid, source_map) for mid in weight_ids]
    with conn.cursor() as cur:
        cur.execute(
            """
            WITH RECURSIVE lineage_chain AS (
                SELECT id, decision_no, hop, agent, parent_id, memory_id, datapack, 1 AS depth
                FROM trace_lineage WHERE decision_no = %s AND parent_id IS NULL
                UNION ALL
                SELECT t.id, t.decision_no, t.hop, t.agent, t.parent_id, t.memory_id, t.datapack, lc.depth + 1
                FROM trace_lineage t JOIN lineage_chain lc ON t.parent_id = lc.id
                WHERE t.decision_no = %s
            ),
            source_weights AS (
                SELECT * FROM unnest(%s::text[], %s::double precision[]) AS sw(memory_id, weight)
            ),
            hop_sizes AS (
                SELECT hop, COUNT(*) AS support_size FROM lineage_chain WHERE memory_id IS NOT NULL GROUP BY hop
            ),
            weighted AS (
                SELECT lc.memory_id,
                    SUM(COALESCE(sw.weight, 1.0) / hs.support_size::double precision) AS raw_score
                FROM lineage_chain lc JOIN hop_sizes hs ON lc.hop = hs.hop
                LEFT JOIN source_weights sw ON sw.memory_id = lc.memory_id
                WHERE lc.memory_id IS NOT NULL GROUP BY lc.memory_id
            ),
            totals AS (SELECT SUM(raw_score) AS total_score FROM weighted),
            hop_count AS (SELECT COUNT(DISTINCT hop) AS n_hops FROM lineage_chain WHERE memory_id IS NOT NULL)
            SELECT w.memory_id, (w.raw_score / t.total_score) AS score, hc.n_hops
            FROM weighted w, totals t, hop_count hc
            WHERE t.total_score > 0 ORDER BY score DESC, w.memory_id ASC LIMIT 1
            """,
            (decision_no, decision_no, weight_ids, weights),
        )
        row = cur.fetchone()
    if not row or not row[0]:
        return None
    mem_id, score, n_hops = str(row[0]), float(row[1]), int(row[2])
    return {
        "memoryId": mem_id,
        "score": round(score, 12),
        "plainEnglish": f"Memory {mem_id} caused {round(score * 100)}% of this decision across {n_hops} causal reasoning hops.",
    }
