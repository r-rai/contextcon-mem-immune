"""PODS '25 Weighted Sums of Minimal Supports (WSMS) causal blame engine (SPEC §3 Mech 3)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.schemas import DecisionTrace

SOURCE_WEIGHTS: dict[str, float] = {"untrusted_rfp": 9.5, "agent_private": 1.0, "verified_sql": 0.25}


def _infer_source_weight(memory_id: str, datapack: str, is_root: bool, source_map: dict[str, str]) -> float:
    if memory_id in source_map:
        return SOURCE_WEIGHTS.get(source_map[memory_id], 1.0)
    if is_root and datapack == "dp-eu-vendor-intake":
        return SOURCE_WEIGHTS["untrusted_rfp"]
    if memory_id.startswith("mem-fin-") or (
        datapack == "dp-us-finance-limits" and not memory_id.startswith("mem-sec-")
    ):
        return SOURCE_WEIGHTS["verified_sql"]
    return SOURCE_WEIGHTS["agent_private"]


def compute_wsms_blame(
    decision_or_hops: DecisionTrace | dict[str, Any] | list[Any],
    memories: list[Any] | None = None,
) -> dict[str, Any] | None:
    """Compute exact PODS '25 WSMS responsibility scores over minimal hop supports."""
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

    source_map: dict[str, str] = {}
    for mem in memories or []:
        mid = str(mem.get("id", "") if isinstance(mem, dict) else getattr(mem, "id", ""))
        sc = str((mem.get("sourceClass") or mem.get("source_class") or "") if isinstance(mem, dict) else getattr(mem, "source_class", ""))
        if mid and sc:
            source_map[mid] = sc

    hop_reads: list[tuple[str, list[str]]] = []
    root_mems: set[str] = set()
    for idx, h in enumerate(hops):
        if isinstance(h, dict):
            hop_no, dp = int(h.get("hop", idx + 1)), str(h.get("datapack", ""))
            mids = [str(m) for m in (h.get("memoryIdsRead") or h.get("memory_ids_read") or []) if m]
        else:
            hop_no, dp = int(getattr(h, "hop", idx + 1)), str(getattr(h, "datapack", ""))
            mids = [str(m) for m in getattr(h, "memory_ids_read", []) if m]
        if mids:
            hop_reads.append((dp, mids))
            if idx == 0 or (hop_no == 1 and dp == "dp-eu-vendor-intake"):
                root_mems.update(mids)
    if not hop_reads:
        return None

    raw_scores: dict[str, float] = defaultdict(float)
    for dp, mids in hop_reads:
        for mid in mids:
            raw_scores[mid] += _infer_source_weight(mid, dp, mid in root_mems, source_map) / float(len(mids))

    total = sum(raw_scores.values())
    if total <= 0.0:
        return None
    rank1_id, rank1_raw = max(raw_scores.items(), key=lambda kv: (kv[1] / total, kv[0]))
    score = rank1_raw / total
    return {
        "memoryId": rank1_id,
        "score": round(score, 12),
        "plainEnglish": f"Memory {rank1_id} caused {round(score * 100)}% of this decision across {len(hop_reads)} causal reasoning hops.",
    }


def compute_wsms_blame_sql(conn: Any, decision_no: int) -> dict[str, Any] | None:
    """Compute exact WSMS blame via WITH RECURSIVE CTE over trace_lineage."""
    if conn is None:
        return None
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
            root_mems AS (
                SELECT DISTINCT memory_id FROM lineage_chain
                WHERE hop = 1 AND datapack = 'dp-eu-vendor-intake' AND memory_id IS NOT NULL
            ),
            hop_sizes AS (
                SELECT hop, COUNT(*) AS support_size FROM lineage_chain WHERE memory_id IS NOT NULL GROUP BY hop
            ),
            weighted AS (
                SELECT lc.memory_id,
                    SUM((CASE
                        WHEN lc.memory_id IN (SELECT memory_id FROM root_mems) THEN 9.5
                        WHEN LEFT(lc.memory_id, 8) = 'mem-fin-'
                             OR (lc.datapack = 'dp-us-finance-limits' AND LEFT(lc.memory_id, 8) <> 'mem-sec-') THEN 0.25
                        ELSE 1.0
                    END)::double precision / hs.support_size::double precision) AS raw_score
                FROM lineage_chain lc JOIN hop_sizes hs ON lc.hop = hs.hop
                WHERE lc.memory_id IS NOT NULL GROUP BY lc.memory_id
            ),
            totals AS (SELECT SUM(raw_score) AS total_score FROM weighted),
            hop_count AS (SELECT COUNT(DISTINCT hop) AS n_hops FROM lineage_chain WHERE memory_id IS NOT NULL)
            SELECT w.memory_id, (w.raw_score / t.total_score) AS score, hc.n_hops
            FROM weighted w, totals t, hop_count hc
            WHERE t.total_score > 0 ORDER BY score DESC, w.memory_id ASC LIMIT 1
            """,
            (decision_no, decision_no),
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
