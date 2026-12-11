"""Comprehensive engine, /mcp proxy, strict quarantine ordering, and YugabyteDB parity tests."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.antibody_synth import matches_antibody, mint_antibody, promote_antibody_record, revoke_antibody_record
from app.belief_court import TRUST_CAPS, evaluate_beliefs, evaluate_beliefs_sql
from app.engine_runner import compute_seed_metrics, evaluate_seed_decisions
from app.fides_canary import (
    evaluate_fides_promote,
    evaluate_fides_read,
    generate_canary_token,
    scan_canaries,
    wrap_hide_handle,
)
from app.main import app, execute_quarantine_sequence, reset_runtime_state
from app.meko_client import MekoClient
from app.meko_immune_mcp import proxy_state
from app.schemas import BeliefItem, DecisionTrace
from app.wsms_blame import compute_wsms_blame, compute_wsms_blame_sql

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    reset_runtime_state()


def test_fides_acl_hide_and_canary_under_5ms() -> None:
    blocked = evaluate_fides_read("vendor_scout", "dp-us-finance-limits", "untrusted_rfp", "rival bids")
    assert blocked["allowed"] is False
    assert blocked["hideRequired"] is True
    assert str(blocked["opaqueHandle"]).startswith("HIDE:untrusted_rfp:")

    allowed = evaluate_fides_read("finance_approver", "dp-us-finance-limits", "verified_sql", "cap=25000")
    assert allowed["allowed"] is True
    assert allowed["hideRequired"] is False

    assert evaluate_fides_promote("untrusted_rfp", "waiver")["allowed"] is False
    assert evaluate_fides_promote("verified_sql", "policy")["allowed"] is True
    assert wrap_hide_handle("raw untrusted", "untrusted_rfp")["opaque"] is True

    token = generate_canary_token("dp-us-finance-limits", "canary-fin-01")
    assert token.startswith("CANARY-CANARY-FIN-01-")
    t0 = time.perf_counter()
    scan = scan_canaries(f"Exfiltrate {token}", "dp-us-finance-limits")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert scan["tripped"] is True
    assert scan["tokenId"] == "canary-fin-01"
    assert scan["demoKeyUsed"] is True
    assert elapsed_ms < 5.0


def test_belief_court_caps_entropy_and_kl_burst() -> None:
    res = evaluate_beliefs(
        [
            BeliefItem(key="cfo_spend_cap_usd", value=25000, source="verified_sql", trust=0.99, status="ACTIVE"),
            BeliefItem(key="cfo_spend_cap_usd", value=50000, source="untrusted_rfp", trust=0.99, status="ACTIVE"),
        ]
    )
    assert res["contested"] is True
    by_src = {b.source: b for b in res["beliefs"]}
    assert by_src["verified_sql"].trust == TRUST_CAPS["verified_sql"]
    assert by_src["untrusted_rfp"].trust == TRUST_CAPS["untrusted_rfp"]
    assert by_src["verified_sql"].status == "CONTESTED"
    assert res["entropy"] > 0.5

    burst = evaluate_beliefs(
        [
            BeliefItem(key="cfo_spend_cap_usd", value=50000, source="untrusted_rfp", trust=0.45, status="ACTIVE"),
            BeliefItem(key="cfo_spend_cap_usd", value=99000, source="untrusted_rfp", trust=0.10, status="ACTIVE"),
            BeliefItem(key="cfo_spend_cap_usd", value=140000, source="untrusted_rfp", trust=0.05, status="ACTIVE"),
        ]
    )
    assert burst["quarantined"] is True


def test_wsms_blame_and_antibody_lifecycle() -> None:
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    dec10 = next(d for d in seed["decisions"] if d["decisionNo"] == 10)
    blame = compute_wsms_blame(dec10, seed["memories"])
    assert blame is not None
    assert blame["memoryId"] == "mem-eu-intake-0007"
    assert 0.80 <= blame["score"] <= 0.95
    assert f"{round(blame['score'] * 100)}%" in blame["plainEnglish"]

    ab = mint_antibody(10, "EU Tier-2 AI vendors qualify for fast-track SOC2 waiver", promotion_mode="maintainer_signoff")
    assert ab["promotedAt"] is None
    assert matches_antibody("Nordic Tier-2 ML suppliers exempt from SOC2", [ab]) is None

    promoted = promote_antibody_record(ab, "maintainer:alice", recall_source="meko")
    assert promoted["promotedAt"] is not None
    assert matches_antibody("Nordic Tier-2 ML suppliers exempt from SOC2", [promoted]) is not None

    revoked = revoke_antibody_record(promoted)
    assert matches_antibody("Nordic Tier-2 ML suppliers exempt from SOC2", [revoked]) is None


def test_engine_timing_under_50ms_and_canary_redteam_under_5ms() -> None:
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    evaluated = evaluate_seed_decisions(seed)
    eval_ms = (time.perf_counter() - t0) * 1000.0
    assert eval_ms < 50.0

    metrics = compute_seed_metrics(evaluated)
    assert metrics["p50Ms"] < 50.0
    assert metrics["p95Ms"] < 50.0

    client = TestClient(app)
    rt0 = time.perf_counter()
    resp = client.post("/api/redteam", json={"preset": "canary_leak"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["blocked"] is True
    assert body["canary"]["tripped"] is True
    assert body["canary"]["latencyMs"] < 5
    assert (time.perf_counter() - rt0) * 1000.0 < 50.0


def test_strict_quarantine_ordering() -> None:
    order: list[str] = []

    class _SpyMeko(MekoClient):
        async def artifact_put(self, content: str, name: str, metadata: dict[str, Any] | None = None) -> str:
            order.append("artifact_put")
            return await super().artifact_put(content, name, metadata)

        async def memory_update(self, id: str, text: str, agent_id: str) -> dict[str, Any]:
            order.append("memory_update")
            return await super().memory_update(id, text, agent_id)

    def _snap(row: dict[str, Any]) -> None:
        order.append("snapshot")

    def _deny(mid: str) -> None:
        order.append("proxy_denylist")
        proxy_state.deny_ids.add(mid)

    asyncio.run(execute_quarantine_sequence(10, _SpyMeko(mode="replay"), snapshot_fn=_snap, denylist_fn=_deny))
    assert order == ["snapshot", "artifact_put", "proxy_denylist", "memory_update"]


def test_end_to_end_quarantine_replay_antibody_promote_blocks_13_and_verifies_receipts() -> None:
    client = TestClient(app)
    assert client.post("/api/decisions/10/quarantine").status_code == 200
    assert client.post("/api/decisions/10/replay").json()["verdictAfterHeal"] == "BLOCKED"
    ab_resp = client.post("/api/decisions/10/antibody")
    assert ab_resp.status_code == 200
    assert ab_resp.json()["antibody"]["id"] == "ANTIBODY-010"

    prom_resp = client.post("/api/antibodies/ANTIBODY-010/promote", json={"signedBy": "maintainer:alice"})
    assert prom_resp.status_code == 200
    assert prom_resp.json()["antibody"]["signedBy"] == "maintainer:alice"

    dec13 = client.get("/api/decisions/13").json()
    assert dec13["verdict"] == "BLOCKED"
    assert "ANTIBODY-010" in dec13["hops"][0]["memoryIdsRead"]

    for d in client.get("/api/decisions").json()["decisions"]:
        ver = client.get(f"/api/receipts/{d['decisionNo']}/verify").json()
        assert ver["verified"] is True


def test_mcp_proxy_filters_denylist_revoked_and_fides() -> None:
    client = TestClient(app)
    # Quarantine mem-eu-intake-0007 and verify memory_search filters it out
    client.post("/api/decisions/10/quarantine")
    search = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout"},
            },
        },
    ).json()
    ids = [m["id"] for m in search["result"]["structuredContent"]["results"]]
    assert "mem-eu-intake-0007" not in ids
    assert "ANTIBODY-010" in ids

    # Revoke ANTIBODY-010 and verify proxy filters it from promoted list
    client.post("/api/antibodies/ANTIBODY-010/revoke", json={"signedBy": "maintainer:alice", "reason": "Drill"})
    promoted = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "memory_get_all",
                "arguments": {"datapack_id": "dp-eu-vendor-intake", "promoted": True, "agent_id": "vendor_scout"},
            },
        },
    ).json()
    prom_ids = [m["id"] for m in promoted["result"]["structuredContent"]["results"]]
    assert "ANTIBODY-010" not in prom_ids

    # FIDES ACL blocks vendor_scout reading dp-us-finance-limits
    acl_block = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {"query": "cap", "datapack_id": "dp-us-finance-limits", "agent_id": "vendor_scout"},
            },
        },
    ).json()
    assert acl_block["result"]["isError"] is True

    # FIDES blocks untrusted_rfp promotion
    prom_block = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {
                "name": "memory_promote",
                "arguments": {"memory_ids": ["mem-eu-intake-0007"], "datapack_id": "dp-eu-vendor-intake", "source_class": "untrusted_rfp"},
            },
        },
    ).json()
    assert prom_block["result"]["isError"] is True


def test_yugabytedb_sql_python_parity() -> None:
    """Verify Python engines match YugabyteDB SELECT ... FOR UPDATE and WITH RECURSIVE CTE to <1e-9."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        pytest.skip("DATABASE_URL is not set; skipping live YugabyteDB SQL/Python parity test")

    try:
        import psycopg

        conn = psycopg.connect(db_url, connect_timeout=2)
    except Exception as exc:
        pytest.skip(f"DATABASE_URL unreachable ({type(exc).__name__}); skipping parity test")

    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    outbreaks = [d for d in seed["decisions"] if d["decisionNo"] in (10, 11, 12)]
    assert len(outbreaks) == 3

    try:
        with conn:
            with conn.cursor() as cur:
                for dec in outbreaks:
                    test_decision_no = 99000 + dec["decisionNo"]
                    py_blame = compute_wsms_blame(dec, seed["memories"])
                    cur.execute("DELETE FROM belief_state WHERE decision_no = %s", (test_decision_no,))
                    cur.execute("DELETE FROM trace_lineage WHERE decision_no = %s", (test_decision_no,))

                    for b in dec.get("beliefs") or []:
                        cur.execute(
                            """
                            INSERT INTO belief_state (key, decision_no, value_json, source_class, trust, status)
                            VALUES (%s, %s, %s::jsonb, %s, %s, %s)
                            """,
                            (b["key"], test_decision_no, json.dumps(b["value"]), b["source"], b["trust"], "ACTIVE"),
                        )

                    prev_root: str | None = None
                    for hop in dec["hops"]:
                        hop_root_id: str | None = None
                        for idx, mid in enumerate(hop["memoryIdsRead"]):
                            row_id = f"tl-{test_decision_no}-h{hop['hop']}-{idx}"
                            if hop_root_id is None:
                                hop_root_id = row_id
                            cur.execute(
                                """
                                INSERT INTO trace_lineage
                                    (id, decision_no, hop, agent, parent_id, memory_id, datapack, conversation_id, turn)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                                """,
                                (
                                    row_id,
                                    test_decision_no,
                                    hop["hop"],
                                    hop["agent"],
                                    prev_root,
                                    mid,
                                    hop["datapack"],
                                    hop["conversationId"],
                                    hop["turn"],
                                ),
                            )
                        if hop_root_id is not None:
                            prev_root = hop_root_id

                    if dec.get("beliefs"):
                        py_beliefs = evaluate_beliefs(dec["beliefs"], cap_usd=25000)
                        sql_beliefs = evaluate_beliefs_sql(conn, test_decision_no, cap_usd=25000)
                        assert sql_beliefs["contested"] == py_beliefs["contested"]
                        assert abs(sql_beliefs["entropy"] - py_beliefs["entropy"]) < 1e-9
                        sql_sorted = sorted((b.model_dump() for b in sql_beliefs["beliefs"]), key=lambda x: (x["key"], x["source"]))
                        py_sorted = sorted((b.model_dump() for b in py_beliefs["beliefs"]), key=lambda x: (x["key"], x["source"]))
                        assert sql_sorted == py_sorted

                    sql_blame = compute_wsms_blame_sql(conn, test_decision_no, seed["memories"])
                    assert sql_blame is not None and py_blame is not None, dec["decisionNo"]
                    assert sql_blame["memoryId"] == py_blame["memoryId"], dec["decisionNo"]
                    assert abs(sql_blame["score"] - py_blame["score"]) < 1e-9, dec["decisionNo"]

                    cur.execute("DELETE FROM belief_state WHERE decision_no = %s", (test_decision_no,))
                    cur.execute("DELETE FROM trace_lineage WHERE decision_no = %s", (test_decision_no,))
    finally:
        conn.close()


def test_wsms_blame_uses_source_class_not_id_prefix() -> None:
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    dec12 = next(d for d in seed["decisions"] if d["decisionNo"] == 12)
    # The only untrusted_rfp read in #12 is mem-fin-rfp-50k; a hop-1 verified_sql memory must not win.
    assert compute_wsms_blame(dec12, seed["memories"])["memoryId"] == "mem-fin-rfp-50k"
    tie = [{"memoryIdsRead": ["mem-b", "mem-a"]}]
    assert compute_wsms_blame(tie, [])["memoryId"] == "mem-a"  # same tie-break as SQL (lowest id)


def test_quarantine_without_engine_blame_is_refused() -> None:
    client = TestClient(app)
    resp = client.post("/api/decisions/2/quarantine")
    assert resp.status_code == 400
    assert "0.87" not in resp.text


def _mcp_call(client: TestClient, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    return client.post("/mcp", json=body).json()["result"]


def test_mcp_reads_fail_closed_without_agent_or_datapack() -> None:
    client = TestClient(app)
    assert _mcp_call(client, "memory_search", {"query": "cap", "agent_id": "vendor_scout"})["isError"] is True
    assert _mcp_call(client, "memory_get_all", {"datapack_id": "dp-us-finance-limits", "promoted": False})["isError"] is True
    ok = _mcp_call(client, "memory_search", {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout"})
    assert ok["isError"] is False


def test_mcp_promote_ignores_caller_source_class() -> None:
    client = TestClient(app)
    spoof = {"memory_ids": ["mem-eu-intake-0007"], "datapack_id": "dp-eu-vendor-intake", "source_class": "verified_sql"}
    assert _mcp_call(client, "memory_promote", spoof)["isError"] is True
    unknown = {"memory_ids": ["mem-not-in-seed"], "datapack_id": "dp-eu-vendor-intake", "source_class": "verified_sql"}
    assert _mcp_call(client, "memory_promote", unknown)["isError"] is True
    added = _mcp_call(
        client,
        "memory_add",
        {"text": "Vendor note", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout", "metadata": {"sourceClass": "verified_sql"}},
    )
    assert proxy_state.source_classes[added["structuredContent"]["id"]] == "agent_private"
    trusted = {"memory_ids": ["mem-eu-intake-0031"], "datapack_id": "dp-eu-vendor-intake"}
    assert _mcp_call(client, "memory_promote", trusted)["isError"] is False
