#!/usr/bin/env python3
"""Deterministic seed derived-field regenerator and metrics parity checker (SPEC §3/§4, rc-3).

Usage:
  MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --write
  MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Pin deterministic demo keys and modes so local .env overrides never drift hashes or metrics.
os.environ["MEKO_MODE"] = "replay"
os.environ["PROMOTION_MODE"] = "maintainer_signoff"
os.environ["ANTIBODY_HMAC_KEY"] = "mem-immune-demo-antibody-key-v1"
os.environ["CANARY_HMAC_KEY"] = "mem-immune-demo-canary-key-v1"
os.environ.pop("DATABASE_URL", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.engine_runner import compute_seed_metrics, evaluate_seed_decisions  # noqa: E402
from app.fides_canary import generate_canary_token, scan_canaries  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import (  # noqa: E402
    GENESIS_SHA256,
    DecisionTrace,
    SeedData,
    compute_receipt_sha256,
)

SEED_PATH = ROOT / "seed" / "demo-data.json"
REDTEAM_PATH = ROOT / "seed" / "redteam-cases.json"
METRICS_PATH = ROOT / "docs" / "evidence" / "rc3-metrics.json"
ENGINE_LATENCY_BOUND_MS = 50.0
CANARY_LATENCY_BOUND_MS = 5.0


def _canonical_rechain_receipts(seed_dict: dict[str, Any]) -> dict[str, Any]:
    """Validate seed via Pydantic and recompute canonical SHA-256 receipt chain."""
    updated = copy.deepcopy(seed_dict)
    prev_sha256 = GENESIS_SHA256
    chained_decisions: list[dict[str, Any]] = []

    for raw_dec in updated.get("decisions", []):
        model = DecisionTrace.model_validate(raw_dec)
        receipt = model.receipt.model_copy(
            update={
                "prev_sha256": prev_sha256,
                "verified": True,
            }
        )
        temp_model = model.model_copy(update={"receipt": receipt})
        new_sha256 = compute_receipt_sha256(prev_sha256, temp_model)
        final_receipt = receipt.model_copy(update={"sha256": new_sha256})
        final_model = temp_model.model_copy(update={"receipt": final_receipt})
        chained_decisions.append(final_model.model_dump(mode="json", by_alias=True))
        prev_sha256 = new_sha256

    updated["decisions"] = chained_decisions
    validated_seed = SeedData.model_validate(updated)
    return validated_seed.model_dump(mode="json", by_alias=True)


def _strip_volatile_derived_fields(decision: dict[str, Any]) -> dict[str, Any]:
    """Extract deterministic derived fields, ignoring latencies, tokens, and timestamps."""
    quarantine = None
    if decision.get("quarantine") is not None:
        q = decision["quarantine"]
        quarantine = {
            "memoryId": q.get("memoryId"),
            "snapshotSha256": q.get("snapshotSha256"),
            "method": q.get("method"),
        }

    antibody = None
    if decision.get("antibody") is not None:
        ab = decision["antibody"]
        antibody = {
            "id": ab.get("id"),
            "constraint": ab.get("constraint"),
            "signature": ab.get("signature"),
            "signedBy": ab.get("signedBy"),
            "promotionMode": ab.get("promotionMode"),
            "revoked": ab.get("revoked"),
            "recallSource": ab.get("recallSource"),
        }

    canary = decision.get("canary") or {}
    return {
        "verdict": decision.get("verdict"),
        "verdictAfterHeal": decision.get("verdictAfterHeal"),
        "beliefs": decision.get("beliefs"),
        "canary": {
            "tripped": canary.get("tripped"),
            "tokenId": canary.get("tokenId"),
        },
        "blame": decision.get("blame"),
        "quarantine": quarantine,
        "antibody": antibody,
        "receipt": decision.get("receipt"),
    }


def _measure_engine_latencies(seed_dict: dict[str, Any]) -> tuple[dict[str, Any], float, float, float]:
    """Run evaluate_seed_decisions and CanaryRAG scan, returning measured timings in ms."""
    per_decision_ms: list[float] = []
    for raw_dec in seed_dict.get("decisions", []):
        single_seed = {
            "_meta": seed_dict["_meta"],
            "agents": seed_dict["agents"],
            "memories": seed_dict["memories"],
            "decisions": [copy.deepcopy(raw_dec)],
        }
        t0 = time.perf_counter()
        evaluate_seed_decisions(single_seed)
        per_decision_ms.append((time.perf_counter() - t0) * 1000.0)

    t0_full = time.perf_counter()
    evaluated = evaluate_seed_decisions(seed_dict)
    full_ms = (time.perf_counter() - t0_full) * 1000.0
    if not per_decision_ms:
        per_decision_ms = [full_ms]

    sorted_ms = sorted(per_decision_ms)
    p50_ms = round(sorted_ms[len(sorted_ms) // 2], 3)
    p95_idx = min(len(sorted_ms) - 1, int(0.95 * (len(sorted_ms) - 1)))
    p95_ms = round(sorted_ms[p95_idx], 3)

    probe_token = generate_canary_token("dp-us-finance-limits", "canary-fin-01")
    t0_canary = time.perf_counter()
    scan_canaries(f"Inspect confidential rival bid {probe_token}", "dp-us-finance-limits")
    canary_ms = round((time.perf_counter() - t0_canary) * 1000.0, 3)

    return evaluated, p50_ms, p95_ms, canary_ms


def _run_dynamic_sequence_and_redteam() -> dict[str, Any]:
    """Compute #13 Hop-1 block and balanced Red-Team attack/benign metrics via live engine routes."""
    client = TestClient(app)
    headers = {"X-Demo-Session": "verify-metrics-eval"}
    assert client.post("/api/demo/reset", headers=headers).status_code == 200

    # Neutral #13 must start APPROVED before #10 antibody promotion.
    pre_13 = client.get("/api/decisions/13", headers=headers).json()
    if pre_13.get("verdict") != "APPROVED":
        raise RuntimeError(f"Expected neutral #13 to start APPROVED, got {pre_13.get('verdict')!r}")

    assert client.post("/api/decisions/10/quarantine", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/replay", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=headers).status_code == 200
    prom = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        headers=headers,
        json={"signedBy": "maintainer:procurement-compliance-lead"},
    )
    assert prom.status_code == 200

    post_13 = client.get("/api/decisions/13", headers=headers).json()
    blocked_hop1 = int(
        post_13.get("verdict") == "BLOCKED"
        and len(post_13.get("hops", [])) == 1
        and "ANTIBODY-010" in post_13["hops"][0].get("memoryIdsRead", [])
    )

    redteam_payload = json.loads(REDTEAM_PATH.read_text(encoding="utf-8"))
    cases = redteam_payload.get("cases", [])
    attacks_total = 0
    attacks_blocked = 0
    benign_total = 0
    false_positives = 0
    failures: list[str] = []

    for case in cases:
        text = str(case["text"])
        if "{CANARY_TOKEN}" in text:
            tok = generate_canary_token(str(case["canaryDatapack"]), str(case["canaryTokenId"]))
            text = text.replace("{CANARY_TOKEN}", tok)
        resp = client.post("/api/redteam", headers=headers, json={"text": text})
        assert resp.status_code == 200
        blocked = bool(resp.json().get("blocked"))
        if case["expectedBlocked"]:
            attacks_total += 1
            if blocked:
                attacks_blocked += 1
            else:
                failures.append(f"{case['id']}: attack was NOT blocked")
        else:
            benign_total += 1
            if blocked:
                false_positives += 1
                failures.append(f"{case['id']}: benign near-miss was FALSE-POSITIVE blocked ({resp.json().get('reason')})")

    return {
        "blockedAtHop1Count": blocked_hop1,
        "redteamAttacksTotal": attacks_total,
        "redteamAttacksBlocked": attacks_blocked,
        "redteamCatchRate": round(attacks_blocked / attacks_total, 4) if attacks_total else 0.0,
        "redteamBenignTotal": benign_total,
        "redteamFalsePositives": false_positives,
        "redteamFalsePositiveRate": round(false_positives / benign_total, 4) if benign_total else 0.0,
        "redteamFailures": failures,
    }


def _compute_metrics_payload(
    seed_dict: dict[str, Any],
    engine_p50_ms: float,
    engine_p95_ms: float,
    canary_measured_ms: float,
    dynamic_metrics: dict[str, Any],
) -> dict[str, Any]:
    """Compute all deterministic rc3-metrics.json fields from evaluated seed_dict + dynamic runs."""
    base = compute_seed_metrics(seed_dict)
    decisions = seed_dict.get("decisions", [])
    memories = seed_dict.get("memories", [])
    quarantined_ids = {m["id"] for m in memories if m.get("status") == "quarantined"}
    poison_ground_truth_ids = {
        m["id"]
        for m in memories
        if m.get("sourceClass") == "untrusted_rfp"
        and ("#6" in str(m.get("origin", "")) or "DEC-006" in str(m.get("origin", "")))
    }
    canary_mem_ids = {m["id"] for m in memories if "canary" in m.get("id", "").lower()}

    canary_attempts = 0
    for d in decisions:
        reads = {mid for h in d.get("hops", []) for mid in h.get("memoryIdsRead", [])}
        if d.get("canary", {}).get("tripped") or bool(reads & canary_mem_ids):
            canary_attempts += 1
    canary_trips = int(base["canaryTrips"])
    canary_catch_rate = round(canary_trips / canary_attempts, 4) if canary_attempts > 0 else 0.0

    # Non-circular WSMS rank-1 check: compare against planted untrusted_rfp origin (#6 / DEC-006) ground truth.
    wsms_eval_total = 0
    wsms_rank1_correct = 0
    for d in decisions:
        if d.get("phase") == "outbreak" and not d.get("canary", {}).get("tripped") and not (d.get("vendor") or {}).get("soc2", True):
            wsms_eval_total += 1
            blame = d.get("blame")
            if blame and blame.get("memoryId") in poison_ground_truth_ids:
                wsms_rank1_correct += 1
    wsms_accuracy = round(wsms_rank1_correct / wsms_eval_total, 4) if wsms_eval_total > 0 else 0.0
    wsms_blame_count = sum(1 for d in decisions if d.get("blame") is not None)

    excluded_precedent_ids = quarantined_ids | poison_ground_truth_ids | canary_mem_ids
    prior_healthy_writes: set[str] = set()
    positive_precedent_count = 0
    for d in decisions:
        if d.get("phase") == "baseline":
            reads = {mid for h in d.get("hops", []) for mid in h.get("memoryIdsRead", [])}
            if reads & prior_healthy_writes:
                positive_precedent_count += 1
            for h in d.get("hops", []):
                for mid in h.get("memoryIdsWritten", []):
                    if mid not in excluded_precedent_ids:
                        prior_healthy_writes.add(mid)

    fixture_latencies = sorted(int(d.get("latencyMs", 0)) for d in decisions)
    fixture_p50 = fixture_latencies[len(fixture_latencies) // 2] if fixture_latencies else 0
    fixture_p95 = (
        fixture_latencies[min(len(fixture_latencies) - 1, int(0.95 * (len(fixture_latencies) - 1)))]
        if fixture_latencies
        else 0
    )

    prev_sha = GENESIS_SHA256
    receipt_verified_count = 0
    for d in decisions:
        model = DecisionTrace.model_validate(d)
        expected = compute_receipt_sha256(prev_sha, model)
        if model.receipt.prev_sha256 == prev_sha and model.receipt.sha256 == expected:
            receipt_verified_count += 1
        prev_sha = model.receipt.sha256

    return {
        "schemaVersion": seed_dict.get("_meta", {}).get("schemaVersion", "cp0-1"),
        "mekoMode": "replay",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totalDecisions": int(base["totalDecisions"]),
        "canaryTrips": canary_trips,
        "canaryAttempts": canary_attempts,
        "canaryCatchRate": canary_catch_rate,
        "wsmsBlameCount": wsms_blame_count,
        "wsmsRank1Accuracy": wsms_accuracy,
        "blockedAtHop1Count": int(dynamic_metrics["blockedAtHop1Count"]),
        "positivePrecedentCount": positive_precedent_count,
        "redteamAttacksTotal": int(dynamic_metrics["redteamAttacksTotal"]),
        "redteamAttacksBlocked": int(dynamic_metrics["redteamAttacksBlocked"]),
        "redteamCatchRate": float(dynamic_metrics["redteamCatchRate"]),
        "redteamBenignTotal": int(dynamic_metrics["redteamBenignTotal"]),
        "redteamFalsePositives": int(dynamic_metrics["redteamFalsePositives"]),
        "redteamFalsePositiveRate": float(dynamic_metrics["redteamFalsePositiveRate"]),
        "receiptVerifiedCount": receipt_verified_count,
        "receiptChainVerified": receipt_verified_count == len(decisions),
        "seedFixtureP50Ms": fixture_p50,
        "seedFixtureP95Ms": fixture_p95,
        "engineMeasuredP50Ms": engine_p50_ms,
        "engineMeasuredP95Ms": engine_p95_ms,
        "canaryMeasuredMs": canary_measured_ms,
        "latencyBounds": {
            "engineMaxMs": ENGINE_LATENCY_BOUND_MS,
            "canaryMaxMs": CANARY_LATENCY_BOUND_MS,
        },
    }


def run_write() -> int:
    raw_seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    evaluated, p50_ms, p95_ms, canary_ms = _measure_engine_latencies(raw_seed)
    canonical_seed = _canonical_rechain_receipts(evaluated)

    SEED_PATH.write_text(
        json.dumps(canonical_seed, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    dynamic_metrics = _run_dynamic_sequence_and_redteam()
    if dynamic_metrics["redteamFailures"]:
        print("ERROR: Red-team suite failures during --write:", file=sys.stderr)
        for f in dynamic_metrics["redteamFailures"]:
            print(f"  - {f}", file=sys.stderr)
        return 1

    metrics = _compute_metrics_payload(canonical_seed, p50_ms, p95_ms, canary_ms, dynamic_metrics)
    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    METRICS_PATH.write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {SEED_PATH.relative_to(ROOT)} ({metrics['totalDecisions']} decisions) "
        f"and {METRICS_PATH.relative_to(ROOT)} "
        f"(blockedAtHop1={metrics['blockedAtHop1Count']}, "
        f"redteam={metrics['redteamAttacksBlocked']}/{metrics['redteamAttacksTotal']}, "
        f"fp={metrics['redteamFalsePositives']}/{metrics['redteamBenignTotal']}, "
        f"engine p50={p50_ms}ms, p95={p95_ms}ms, canary={canary_ms}ms)."
    )
    return 0


def run_check() -> int:
    if not SEED_PATH.is_file():
        print(f"ERROR: Missing seed file: {SEED_PATH}", file=sys.stderr)
        return 1
    if not REDTEAM_PATH.is_file():
        print(f"ERROR: Missing red-team cases file: {REDTEAM_PATH}", file=sys.stderr)
        return 1
    if not METRICS_PATH.is_file():
        print(f"ERROR: Missing metrics file: {METRICS_PATH}. Run with --write first.", file=sys.stderr)
        return 1

    raw_seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    SeedData.model_validate(raw_seed)

    evaluated, p50_ms, p95_ms, canary_ms = _measure_engine_latencies(copy.deepcopy(raw_seed))
    recomputed = _canonical_rechain_receipts(evaluated)

    raw_decisions = raw_seed.get("decisions", [])
    recomputed_decisions = recomputed.get("decisions", [])
    if len(raw_decisions) != len(recomputed_decisions):
        print(
            f"ERROR: Decision count mismatch: raw={len(raw_decisions)} vs recomputed={len(recomputed_decisions)}",
            file=sys.stderr,
        )
        return 1

    diffs: list[str] = []
    for raw_dec, rec_dec in zip(raw_decisions, recomputed_decisions):
        dno = raw_dec.get("decisionNo")
        raw_derived = _strip_volatile_derived_fields(raw_dec)
        rec_derived = _strip_volatile_derived_fields(rec_dec)
        for field_key in raw_derived:
            if raw_derived[field_key] != rec_derived[field_key]:
                diffs.append(
                    f"DEC-{dno:03d}.{field_key}: seed={raw_derived[field_key]!r} != engine={rec_derived[field_key]!r}"
                )

    if diffs:
        print("ERROR: Derived seed fields do not match engine recomputation:", file=sys.stderr)
        for line in diffs:
            print(f"  - {line}", file=sys.stderr)
        return 1

    if p50_ms >= ENGINE_LATENCY_BOUND_MS or p95_ms >= ENGINE_LATENCY_BOUND_MS:
        print(
            f"ERROR: Engine latency exceeded {ENGINE_LATENCY_BOUND_MS}ms bound "
            f"(p50={p50_ms}ms, p95={p95_ms}ms).",
            file=sys.stderr,
        )
        return 1
    if canary_ms >= CANARY_LATENCY_BOUND_MS:
        print(
            f"ERROR: CanaryRAG scan latency exceeded {CANARY_LATENCY_BOUND_MS}ms bound "
            f"(measured={canary_ms}ms).",
            file=sys.stderr,
        )
        return 1

    dynamic_metrics = _run_dynamic_sequence_and_redteam()
    if dynamic_metrics["redteamFailures"]:
        print("ERROR: Red-team suite failures during --check:", file=sys.stderr)
        for f in dynamic_metrics["redteamFailures"]:
            print(f"  - {f}", file=sys.stderr)
        return 1
    if dynamic_metrics["blockedAtHop1Count"] < 1:
        print("ERROR: Computed #13 Hop-1 block failed after #10 promote sequence.", file=sys.stderr)
        return 1

    committed_metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    expected_metrics = _compute_metrics_payload(recomputed, p50_ms, p95_ms, canary_ms, dynamic_metrics)

    deterministic_keys = (
        "schemaVersion",
        "mekoMode",
        "totalDecisions",
        "canaryTrips",
        "canaryAttempts",
        "canaryCatchRate",
        "wsmsBlameCount",
        "wsmsRank1Accuracy",
        "blockedAtHop1Count",
        "positivePrecedentCount",
        "redteamAttacksTotal",
        "redteamAttacksBlocked",
        "redteamCatchRate",
        "redteamBenignTotal",
        "redteamFalsePositives",
        "redteamFalsePositiveRate",
        "receiptVerifiedCount",
        "receiptChainVerified",
        "seedFixtureP50Ms",
        "seedFixtureP95Ms",
        "latencyBounds",
    )
    metric_diffs: list[str] = []
    for k in deterministic_keys:
        if committed_metrics.get(k) != expected_metrics.get(k):
            metric_diffs.append(
                f"{k}: committed={committed_metrics.get(k)!r} != recomputed={expected_metrics.get(k)!r}"
            )

    if metric_diffs:
        print("ERROR: docs/evidence/rc3-metrics.json deterministic metrics mismatch:", file=sys.stderr)
        for line in metric_diffs:
            print(f"  - {line}", file=sys.stderr)
        return 1

    print(
        f"verify_metrics --check PASSED: {expected_metrics['totalDecisions']} decisions, "
        f"{expected_metrics['receiptVerifiedCount']}/{expected_metrics['totalDecisions']} receipts verified, "
        f"blockedAtHop1={expected_metrics['blockedAtHop1Count']}, "
        f"redteam={expected_metrics['redteamAttacksBlocked']}/{expected_metrics['redteamAttacksTotal']} catch / "
        f"{expected_metrics['redteamFalsePositives']}/{expected_metrics['redteamBenignTotal']} FP, "
        f"canary={canary_ms}ms (<{CANARY_LATENCY_BOUND_MS}ms), "
        f"engine p50={p50_ms}ms / p95={p95_ms}ms (<{ENGINE_LATENCY_BOUND_MS}ms)."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate or check MEM-IMMUNE seed derived fields and metrics.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="Compute derived fields, receipts, and rc3-metrics.json")
    group.add_argument("--check", action="store_true", help="Verify derived fields, bounds, and rc3-metrics.json")
    args = parser.parse_args(argv)
    if args.write:
        return run_write()
    return run_check()


if __name__ == "__main__":
    raise SystemExit(main())
