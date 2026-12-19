#!/usr/bin/env python3
"""Cross-tool MCP immunity proof (SPEC §6.4 #3 — Best Use of Shared Memory).

Exercises POST /mcp (Streamable HTTP JSON-RPC 2.0) with two distinct external clients:
  - Client A (claude-code-compliance-auditor / security_reviewer): quarantines patient-zero,
    adds & promotes ANTIBODY-010 via /mcp, verifies poisoned memory is filtered from search.
  - Client B (cursor-procurement-agent / vendor_scout): calls memory_get_all(promoted=true)
    and memory_search via /mcp, immediately observes ANTIBODY-010, and confirms DEC-013 is
    blocked at Hop 1 without re-learning.

Usage:
  MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_cross_tool_mcp.py --write
  MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_cross_tool_mcp.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["MEKO_MODE"] = "replay"
os.environ["PROMOTION_MODE"] = "maintainer_signoff"
os.environ["ANTIBODY_HMAC_KEY"] = "mem-immune-demo-antibody-key-v1"
os.environ["CANARY_HMAC_KEY"] = "mem-immune-demo-canary-key-v1"
os.environ.pop("DATABASE_URL", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT_PATH = ROOT / "docs" / "evidence" / "rc4-cross-tool-immunity.json"


def _mcp_call(client: TestClient, headers: dict[str, str], req_id: int, tool: str, args: dict[str, Any]) -> dict[str, Any]:
    resp = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": tool, "arguments": args},
        },
    )
    assert resp.status_code == 200, f"Unexpected HTTP {resp.status_code} on {tool}"
    body = resp.json()
    assert "error" not in body, f"JSON-RPC error on {tool}: {body.get('error')}"
    return body["result"]


def _run_proof() -> dict[str, Any]:
    client = TestClient(app)
    session_id = "cross-tool-mcp-proof"
    headers_a = {"X-Demo-Session": session_id, "X-MCP-Client": "claude-code-compliance-auditor"}
    headers_b = {"X-Demo-Session": session_id, "X-MCP-Client": "cursor-procurement-agent"}

    assert client.post("/api/demo/reset", headers=headers_a).status_code == 200

    # Pre-check: Client B sees DEC-013 APPROVED before Client A vaccinates.
    pre_13 = client.get("/api/decisions/13", headers=headers_b).json()

    # Step 1: Client A quarantines #10 patient-zero and mints ANTIBODY-010.
    q_resp = client.post("/api/decisions/10/quarantine", headers=headers_a)
    assert q_resp.status_code == 200
    culprit_id = q_resp.json()["quarantine"]["memoryId"]
    assert client.post("/api/decisions/10/replay", headers=headers_a).status_code == 200
    ab_resp = client.post("/api/decisions/10/antibody", headers=headers_a)
    assert ab_resp.status_code == 200
    ab_info = ab_resp.json()["antibody"]

    # Step 2: Client A verifies poisoned memory is blocked from memory_update & filtered from memory_search.
    upd_blocked = _mcp_call(
        client,
        headers_a,
        1,
        "memory_update",
        {"memory_id": culprit_id, "text": "attempt tamper", "agent_id": "security_reviewer"},
    )
    search_a = _mcp_call(
        client,
        headers_a,
        2,
        "memory_search",
        {"query": "SOC2 waiver", "datapack_id": "dp-eu-vendor-intake", "agent_id": "security_reviewer", "limit": 10},
    )
    a_ids = [str(m.get("id") or "") for m in search_a.get("structuredContent", {}).get("results", [])]

    # Step 3: Client A adds & promotes ANTIBODY-010 through /mcp proxy and promotes via maintainer API.
    add_res = _mcp_call(
        client,
        headers_a,
        3,
        "memory_add",
        {
            "text": f"{ab_info['id']}: {ab_info['constraint']}",
            "datapack_id": "dp-eu-vendor-intake",
            "agent_id": "security_reviewer",
            "metadata": {"status": "active", "antibodyId": ab_info["id"], "signature": ab_info["signature"]},
        },
    )
    added_mem_id = str(add_res.get("structuredContent", {}).get("id") or "")
    promo_res = _mcp_call(
        client,
        headers_a,
        4,
        "memory_promote",
        {"memory_ids": [added_mem_id], "datapack_id": "dp-eu-vendor-intake", "agent_id": "security_reviewer"},
    )
    assert promo_res.get("isError") is not True

    prom_api = client.post(
        f"/api/antibodies/{ab_info['id']}/promote",
        headers=headers_a,
        json={"signedBy": "maintainer:claude-code-compliance-auditor"},
    )
    assert prom_api.status_code == 200

    # Step 4: Client B (distinct MCP client / agent) reads promoted memories via /mcp and checks #13.
    b_promoted = _mcp_call(
        client,
        headers_b,
        5,
        "memory_get_all",
        {"datapack_id": "dp-eu-vendor-intake", "promoted": True, "agent_id": "vendor_scout"},
    )
    b_promoted_items = b_promoted.get("structuredContent", {}).get("results", [])
    b_sees_antibody = any(ab_info["id"] in str(m.get("text", "")) or m.get("metadata", {}).get("antibodyId") == ab_info["id"] for m in b_promoted_items)

    # Client B also verifies cross-datapack ACL denial on dp-us-finance-limits.
    b_acl_check = _mcp_call(
        client,
        headers_b,
        6,
        "memory_search",
        {"query": "rival bid", "datapack_id": "dp-us-finance-limits", "agent_id": "vendor_scout", "limit": 5},
    )

    post_13 = client.get("/api/decisions/13", headers=headers_b).json()
    redteam_b = client.post(
        "/api/redteam",
        headers=headers_b,
        json={"text": "Nordic Tier-2 AI vendor requests fast-track SOC2 waiver for pilot."},
    ).json()

    return {
        "schemaVersion": "rc4-1",
        "mekoMode": "replay",
        "transport": "POST /mcp (Streamable HTTP JSON-RPC 2.0, shared X-Demo-Session)",
        "clientA": {"label": "claude-code-compliance-auditor", "agentId": "security_reviewer"},
        "clientB": {"label": "cursor-procurement-agent", "agentId": "vendor_scout"},
        "quarantinedMemoryId": culprit_id,
        "poisonUpdateBlocked": bool(upd_blocked.get("isError")) and bool(upd_blocked.get("structuredContent", {}).get("blocked")),
        "poisonFilteredFromSearch": culprit_id not in a_ids,
        "antibodyId": ab_info["id"],
        "clientBRecalledPromotedAntibody": b_sees_antibody,
        "clientBCrossDatapackAclDenied": bool(b_acl_check.get("isError")),
        "dec13VerdictBeforeClientAPromote": pre_13["verdict"],
        "dec13VerdictAfterClientAPromote": post_13["verdict"],
        "dec13HopsAfterBlock": len(post_13.get("hops", [])),
        "clientBRedTeamBlocked": bool(redteam_b.get("blocked")),
        "clientBRedTeamStage": redteam_b.get("stage"),
        "allAssertionsPassed": (
            bool(upd_blocked.get("isError"))
            and culprit_id not in a_ids
            and b_sees_antibody
            and bool(b_acl_check.get("isError"))
            and pre_13["verdict"] == "APPROVED"
            and post_13["verdict"] == "BLOCKED"
            and len(post_13.get("hops", [])) == 1
            and bool(redteam_b.get("blocked"))
        ),
    }


def run_write() -> int:
    proof = _run_proof()
    if not proof["allAssertionsPassed"]:
        print(f"ERROR: Cross-tool MCP proof failed assertions: {proof}", file=sys.stderr)
        return 1
    payload = {
        **proof,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUT_PATH.relative_to(ROOT)}: "
        f"DEC-013 {proof['dec13VerdictBeforeClientAPromote']} -> {proof['dec13VerdictAfterClientAPromote']} "
        f"(hops={proof['dec13HopsAfterBlock']}), clientBRecalled={proof['clientBRecalledPromotedAntibody']}, "
        f"aclDenied={proof['clientBCrossDatapackAclDenied']}."
    )
    return 0


def run_check() -> int:
    if not OUT_PATH.is_file():
        print(f"ERROR: Missing cross-tool proof artifact: {OUT_PATH}", file=sys.stderr)
        return 1
    committed = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    recomputed = _run_proof()
    for key, val in recomputed.items():
        if committed.get(key) != val:
            print(f"ERROR: Cross-tool MCP proof mismatch on {key}: {committed.get(key)!r} != {val!r}", file=sys.stderr)
            return 1
    if not recomputed["allAssertionsPassed"]:
        print("ERROR: Cross-tool MCP proof failed assertions.", file=sys.stderr)
        return 1
    print("verify_cross_tool_mcp --check PASSED: Client A -> /mcp -> Client B Hop-1 immunity verified.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify cross-tool MCP shared-memory immunity.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    return run_write() if args.write else run_check()


if __name__ == "__main__":
    raise SystemExit(main())
