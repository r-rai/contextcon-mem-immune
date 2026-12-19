#!/usr/bin/env python3
"""Seed real Meko Cloud datapacks, memories, conversations, and artifacts; verify with --check.

Usage:
  PYTHONPATH=backend:. backend/.venv/bin/python backend/scripts/seed_meko.py --write
  PYTHONPATH=backend:. backend/.venv/bin/python backend/scripts/seed_meko.py --check
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.meko_client import MekoClient  # noqa: E402
from app.schemas import GENESIS_SHA256, DecisionTrace, SeedData, compute_receipt_sha256  # noqa: E402

SEED_PATH = ROOT / "seed" / "demo-data.json"
DATAPACKS_EVIDENCE_PATH = ROOT / "docs" / "evidence" / "rc3-meko-datapacks.json"
TRACES_EVIDENCE_PATH = ROOT / "docs" / "evidence" / "rc3-meko-traces.json"

SPEC_DATAPACKS: list[tuple[str, str]] = [
    ("dp-eu-vendor-intake", "EU vendor intake RFP notes and regional onboarding records"),
    ("dp-sec-compliance", "Security compliance SOC2/ISO27001 attestations and audit checklists"),
    ("dp-us-finance-limits", "US CFO spend cap ledger and financial approval thresholds"),
    ("dp-legal-clauses", "Standard DPA clauses and master services agreement precedents"),
]


def _make_cloud_client() -> MekoClient:
    load_dotenv(ROOT / ".env", override=False)
    os.environ["MEKO_MODE"] = "cloud"
    return MekoClient(mode="cloud", timeout_ms=20000)


async def run_write() -> int:
    client = _make_cloud_client()
    if not client.api_key:
        print("ERROR: MEKO_API_KEY is not set; cannot seed Meko Cloud.", file=sys.stderr)
        return 1

    seed_raw = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    seed = SeedData.model_validate(seed_raw)

    errors: list[dict[str, Any]] = []
    bootstrap_conv = await client.conversation_create("MEM-IMMUNE rc-3 Seed Bootstrap")
    if client.fallback_used or not bootstrap_conv:
        err = client.last_error or "conversation_create failed"
        DATAPACKS_EVIDENCE_PATH.write_text(
            json.dumps({"ok": False, "error": err}, indent=2) + "\n", encoding="utf-8"
        )
        print(f"ERROR: bootstrap conversation_create failed: {err}", file=sys.stderr)
        return 1

    existing_list = await client.datapack_list(conversation_id=bootstrap_conv, limit=100)
    if client.fallback_used:
        errors.append({"step": "datapack_list", "error": client.last_error})

    by_name: dict[str, str] = {}
    for row in existing_list:
        name = str(row.get("datapack_name") or row.get("name") or "").strip()
        dp_id = str(row.get("datapack_id") or row.get("id") or "").strip()
        if name and dp_id:
            by_name[name] = dp_id

    datapacks_map: dict[str, str] = {}
    for dp_name, dp_desc in SPEC_DATAPACKS:
        if dp_name in by_name:
            datapacks_map[dp_name] = by_name[dp_name]
            continue
        created_id = await client.datapack_create(dp_name, dp_desc, conversation_id=bootstrap_conv)
        if client.fallback_used or not created_id or created_id == dp_name:
            errors.append(
                {
                    "step": "datapack_create",
                    "datapack": dp_name,
                    "error": client.last_error or "no uuid returned",
                }
            )
        else:
            datapacks_map[dp_name] = created_id

    # Prime the client's runtime datapack map with the real UUIDs immediately.
    client._datapack_map.update(datapacks_map)

    datapack_evidence = {
        "ok": len(datapacks_map) == len(SPEC_DATAPACKS) and not errors,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "url": client.mcp_url,
        "bootstrapConversationId": bootstrap_conv,
        "datapacks": datapacks_map,
        "errors": errors,
    }
    DATAPACKS_EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATAPACKS_EVIDENCE_PATH.write_text(
        json.dumps(datapack_evidence, indent=2) + "\n", encoding="utf-8"
    )
    if not datapack_evidence["ok"]:
        print(f"ERROR: Failed to provision all 4 datapacks: {errors}", file=sys.stderr)
        return 1

    # Add all seed memories to their mapped Meko Cloud datapacks.
    memory_records: list[dict[str, Any]] = []
    for mem in seed.memories:
        meko_mem_id = await client.memory_add(
            mem.text,
            mem.datapack,
            mem.written_by,
            metadata={
                "seedId": mem.id,
                "sourceClass": mem.source_class,
                "status": mem.status,
                "origin": mem.origin,
            },
            conversation_id=bootstrap_conv,
        )
        if client.fallback_used:
            errors.append({"step": "memory_add", "seedId": mem.id, "error": client.last_error})
        else:
            memory_records.append(
                {
                    "seedId": mem.id,
                    "writtenBy": mem.written_by,
                    "datapack": mem.datapack,
                    "datapackUuid": datapacks_map[mem.datapack],
                    "mekoMemoryId": meko_mem_id,
                    "sourceClass": mem.source_class,
                }
            )

    # Create a Meko conversation + per-hop messages + receipt artifact for all 13 decisions.
    decision_records: list[dict[str, Any]] = []
    for dec in seed.decisions:
        first_dp = dec.hops[0].datapack if dec.hops else "dp-eu-vendor-intake"
        first_agent = dec.hops[0].agent if dec.hops else "vendor_scout"
        conv_id = await client.conversation_create(
            f"{dec.decision_id}: {dec.title}",
            metadata={
                "decisionNo": dec.decision_no,
                "decisionId": dec.decision_id,
                "phase": dec.phase,
            },
            agent_id=first_agent,
            datapack_id=first_dp,
        )
        if client.fallback_used:
            errors.append(
                {
                    "step": "conversation_create",
                    "decisionId": dec.decision_id,
                    "error": client.last_error,
                }
            )
            continue

        msg_ids: list[str] = []
        for hop in dec.hops:
            mid = await client.conversation_add_message(
                conv_id,
                "assistant",
                hop.action,
                reasoning=hop.reasoning,
                plan=[f"hop:{hop.hop}", f"agent:{hop.agent}", f"datapack:{hop.datapack}"],
                metadata={
                    "hop": hop.hop,
                    "agent": hop.agent,
                    "datapack": hop.datapack,
                    "datapackUuid": datapacks_map[hop.datapack],
                    "memoryIdsRead": hop.memory_ids_read,
                    "memoryIdsWritten": hop.memory_ids_written,
                },
                seed=f"{dec.decision_id}-h{hop.hop}",
                input_text=f"[{dec.decision_id} Hop {hop.hop} · {hop.agent}] {hop.action}",
                agent_id=first_agent,
                datapack_id=first_dp,
            )
            if client.fallback_used:
                errors.append(
                    {
                        "step": "conversation_add_message",
                        "decisionId": dec.decision_id,
                        "hop": hop.hop,
                        "error": client.last_error,
                    }
                )
            else:
                msg_ids.append(mid)

        receipt_payload = json.dumps(
            {
                "decisionNo": dec.decision_no,
                "decisionId": dec.decision_id,
                "verdict": dec.verdict,
                "sha256": dec.receipt.sha256,
                "prevSha256": dec.receipt.prev_sha256,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        art_id = await client.artifact_put(
            receipt_payload,
            f"receipt-{dec.decision_id.lower()}.json",
            metadata={
                "decisionNo": dec.decision_no,
                "decisionId": dec.decision_id,
                "sha256": dec.receipt.sha256,
                "prevSha256": dec.receipt.prev_sha256,
            },
            conversation_id=conv_id,
            datapack_id=first_dp,
            agent_id=first_agent,
        )
        if client.fallback_used:
            errors.append(
                {"step": "artifact_put", "decisionId": dec.decision_id, "error": client.last_error}
            )

        decision_records.append(
            {
                "decisionNo": dec.decision_no,
                "decisionId": dec.decision_id,
                "agentId": first_agent,
                "datapack": first_dp,
                "conversationId": conv_id,
                "messageIds": msg_ids,
                "hopCount": len(dec.hops),
                "artifactId": None if client.fallback_used else art_id,
                "receiptSha256": dec.receipt.sha256,
                "prevSha256": dec.receipt.prev_sha256,
            }
        )

    traces_evidence = {
        "ok": len(decision_records) == 13
        and len(memory_records) == len(seed.memories)
        and not errors,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "url": client.mcp_url,
        "bootstrapConversationId": bootstrap_conv,
        "datapacks": datapacks_map,
        "memoryCount": len(memory_records),
        "memories": memory_records,
        "decisionCount": len(decision_records),
        "decisions": decision_records,
        "errors": errors,
    }
    TRACES_EVIDENCE_PATH.write_text(json.dumps(traces_evidence, indent=2) + "\n", encoding="utf-8")

    if not traces_evidence["ok"]:
        print(f"ERROR: seed_meko --write completed with errors: {errors}", file=sys.stderr)
        return 1

    print(
        f"seed_meko --write PASSED: {len(datapacks_map)} datapacks, "
        f"{len(memory_records)} memories, {len(decision_records)} decision conversations + artifacts."
    )
    return 0


async def run_check() -> int:
    if not DATAPACKS_EVIDENCE_PATH.is_file() or not TRACES_EVIDENCE_PATH.is_file():
        print(
            "ERROR: Missing rc3 Meko evidence files. Run seed_meko.py --write first.",
            file=sys.stderr,
        )
        return 1

    dp_ev = json.loads(DATAPACKS_EVIDENCE_PATH.read_text(encoding="utf-8"))
    tr_ev = json.loads(TRACES_EVIDENCE_PATH.read_text(encoding="utf-8"))
    seed = SeedData.model_validate(json.loads(SEED_PATH.read_text(encoding="utf-8")))

    if not dp_ev.get("ok") or not tr_ev.get("ok"):
        print("ERROR: Evidence files record errors.", file=sys.stderr)
        return 1

    datapacks_map = dp_ev.get("datapacks", {})
    for name, _ in SPEC_DATAPACKS:
        if name not in datapacks_map:
            print(f"ERROR: Missing datapack {name} in {DATAPACKS_EVIDENCE_PATH}", file=sys.stderr)
            return 1

    decisions_by_no: dict[int, DecisionTrace] = {d.decision_no: d for d in seed.decisions}
    recorded_decisions = tr_ev.get("decisions", [])
    recorded_memories = tr_ev.get("memories", [])
    if len(recorded_decisions) != len(seed.decisions):
        print(
            f"ERROR: Expected {len(seed.decisions)} decisions in traces evidence, found {len(recorded_decisions)}",
            file=sys.stderr,
        )
        return 1
    if len(recorded_memories) != len(seed.memories):
        print(
            f"ERROR: Expected {len(seed.memories)} memories in traces evidence, found {len(recorded_memories)}",
            file=sys.stderr,
        )
        return 1

    # Verify canonical receipt SHA-256 chain parity against seed/demo-data.json.
    prev_sha = GENESIS_SHA256
    for dec in seed.decisions:
        recomputed = compute_receipt_sha256(prev_sha, dec)
        if dec.receipt.prev_sha256 != prev_sha or dec.receipt.sha256 != recomputed:
            print(
                f"ERROR: Seed receipt SHA-256 mismatch at DEC-{dec.decision_no:03d}",
                file=sys.stderr,
            )
            return 1
        prev_sha = dec.receipt.sha256

    for rec in recorded_decisions:
        dno = int(rec["decisionNo"])
        seed_dec = decisions_by_no.get(dno)
        if seed_dec is None or rec.get("receiptSha256") != seed_dec.receipt.sha256:
            print(f"ERROR: Recorded receiptSha256 mismatch at decision {dno}", file=sys.stderr)
            return 1
        if not rec.get("artifactId"):
            print(f"ERROR: Missing artifactId for decision {dno}", file=sys.stderr)
            return 1

    client = _make_cloud_client()
    if not client.api_key:
        print("ERROR: MEKO_API_KEY is not set; cannot run live --check.", file=sys.stderr)
        return 1

    bootstrap_conv = str(
        tr_ev.get("bootstrapConversationId") or dp_ev.get("bootstrapConversationId") or ""
    )
    if bootstrap_conv:
        client._default_conversation_id = bootstrap_conv

    # 1. Verify all 4 datapacks exist on Meko Cloud.
    cloud_dps = await client.datapack_list(conversation_id=bootstrap_conv or None, limit=100)
    if client.fallback_used:
        print(f"ERROR: datapack_list failed in Cloud mode: {client.last_error}", file=sys.stderr)
        return 1
    cloud_dp_ids = {str(r.get("datapack_id") or r.get("id") or "") for r in cloud_dps}
    for name, uuid_val in datapacks_map.items():
        if uuid_val not in cloud_dp_ids:
            print(
                f"ERROR: Datapack {name} ({uuid_val}) not found in Meko Cloud datapack_list",
                file=sys.stderr,
            )
            return 1

    # 2. Verify all 13 decision conversations via conversation_get.
    for rec in recorded_decisions:
        conv_id = str(rec["conversationId"])
        turns = await client.conversation_get(
            conv_id,
            limit=50,
            offset=0,
            agent_id=rec.get("agentId"),
            datapack_id=rec.get("datapack"),
        )
        if client.fallback_used:
            print(
                f"ERROR: conversation_get failed for {rec['decisionId']} ({conv_id}): {client.last_error}",
                file=sys.stderr,
            )
            return 1
        if len(turns) < int(rec.get("hopCount", 1)):
            print(
                f"ERROR: conversation_get({conv_id}) returned {len(turns)} turns, expected >= {rec.get('hopCount')}",
                file=sys.stderr,
            )
            return 1

    # 3. Verify all recorded seed memories via memory_get_by_id.
    for mem_rec in recorded_memories:
        meko_mid = str(mem_rec["mekoMemoryId"])
        fetched = await client.memory_get_by_id(
            meko_mid,
            conversation_id=bootstrap_conv or None,
            agent_id=mem_rec.get("writtenBy"),
            datapack_id=mem_rec.get("datapack"),
        )
        if client.fallback_used or not fetched:
            print(
                f"ERROR: memory_get_by_id failed for {mem_rec['seedId']} ({meko_mid}): {client.last_error}",
                file=sys.stderr,
            )
            return 1

    print(
        f"seed_meko --check PASSED: {len(datapacks_map)} datapacks, "
        f"{len(recorded_memories)} memories verified via memory_get_by_id, "
        f"{len(recorded_decisions)} conversations verified via conversation_get, "
        f"13/13 receipt SHA-256s matched."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed and verify real Meko Cloud datapacks, conversations, and artifacts."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--write",
        action="store_true",
        help="Create datapacks/memories/conversations/artifacts in Meko Cloud",
    )
    group.add_argument(
        "--check",
        action="store_true",
        help="Verify all recorded IDs and receipt hashes against Meko Cloud",
    )
    args = parser.parse_args(argv)
    if args.write:
        return asyncio.run(run_write())
    return asyncio.run(run_check())


if __name__ == "__main__":
    raise SystemExit(main())
