"""Comprehensive engine, /mcp proxy, strict quarantine ordering, and YugabyteDB parity tests."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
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
    # Quarantine mem-eu-intake-0007 and promote ANTIBODY-010, then verify memory_search filters culprit & includes antibody
    client.post("/api/decisions/10/quarantine")
    client.post("/api/decisions/10/antibody")
    client.post("/api/antibodies/ANTIBODY-010/promote", json={"signedBy": "maintainer:alice"})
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


def test_demo_reset_and_two_session_isolation() -> None:
    from app.session_store import SessionManager

    mgr = SessionManager(max_sessions=3, ttl_seconds=3600)
    s1 = mgr.get("s1")
    s2 = mgr.get("s2")
    s3 = mgr.get("s3")
    mgr.get("s1")  # touch s1 so s2 is LRU
    s4 = mgr.get("s4")
    assert mgr.active_count() == 3
    assert mgr.get("s1") is s1
    assert mgr.get("s3") is s3
    assert mgr.get("s4") is s4
    assert mgr.get("s2") is not s2  # s2 was evicted

    client = TestClient(app)
    h_a = {"X-Demo-Session": "visitor-a-uuid"}
    h_b = {"X-Demo-Session": "visitor-b-uuid"}

    rst = client.post("/api/demo/reset", headers=h_a)
    assert rst.status_code == 200
    assert rst.json()["ok"] is True

    assert client.post("/api/decisions/10/quarantine", headers=h_a).status_code == 200
    assert client.post("/api/decisions/10/replay", headers=h_a).json()["verdictAfterHeal"] == "BLOCKED"
    assert client.post("/api/decisions/10/antibody", headers=h_a).status_code == 200
    prom = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        headers=h_a,
        json={"signedBy": "maintainer:session-a"},
    )
    assert prom.status_code == 200
    assert client.get("/api/decisions/13", headers=h_a).json()["verdict"] == "BLOCKED"

    dec10_b = client.get("/api/decisions/10", headers=h_b).json()
    assert dec10_b["verdict"] == "APPROVED"
    assert dec10_b["verdictAfterHeal"] is None
    assert dec10_b["quarantine"] is None
    assert dec10_b["antibody"]["promotedAt"] is None
    assert client.get("/api/decisions/13", headers=h_b).json()["verdict"] == "APPROVED"

    assert client.post("/api/demo/reset", headers=h_a).status_code == 200
    dec10_a_after = client.get("/api/decisions/10", headers=h_a).json()
    assert dec10_a_after["verdictAfterHeal"] is None
    assert dec10_a_after["antibody"]["promotedAt"] is None
    assert client.get("/api/decisions/13", headers=h_a).json()["verdict"] == "APPROVED"


def test_meko_client_sends_mapped_datapack_uuid_in_cloud_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dp_uuid = "11111111-2222-3333-4444-555555555555"
    map_file = tmp_path / "datapacks.json"
    map_file.write_text(json.dumps({"datapacks": {"dp-eu-vendor-intake": dp_uuid}}), encoding="utf-8")
    monkeypatch.setenv("MEKO_DATAPACK_MAP_FILE", str(map_file))
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")

    seen_args: list[tuple[str, dict[str, Any]]] = []

    async def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        method = body.get("method")
        if method == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2025-03-26"}})
        if method == "notifications/initialized":
            return httpx.Response(200, json={"jsonrpc": "2.0", "result": {}})
        if method == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "tools": [
                            {
                                "name": "memory_search",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "query": {"type": "string"},
                                        "datapack_id": {"type": "string"},
                                        "agent_id": {"type": "string"},
                                        "limit": {"type": "integer"},
                                    },
                                },
                            }
                        ]
                    },
                },
            )
        if method == "tools/call":
            p = body["params"]
            seen_args.append((p["name"], p["arguments"]))
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"results": []}}},
            )
        return httpx.Response(404)

    async def _run() -> None:
        client = MekoClient(mode="cloud", transport=httpx.MockTransport(_handler))
        await client.memory_search("waiver", "dp-eu-vendor-intake", "vendor_scout")

    asyncio.run(_run())
    assert seen_args == [
        ("memory_search", {"query": "waiver", "datapack_id": dp_uuid, "agent_id": "vendor_scout", "limit": 10})
    ]


def test_honest_hop1_recall_source_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main as app_main

    def _make_transport(return_antibody: bool) -> httpx.MockTransport:
        async def _handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            method = body.get("method")
            if method == "initialize":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
            if method == "notifications/initialized":
                return httpx.Response(200, json={"jsonrpc": "2.0", "result": {}})
            if method == "tools/list":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": body["id"],
                        "result": {
                            "tools": [
                                {"name": "memory_add", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}, "datapack_id": {"type": "string"}, "agent_id": {"type": "string"}, "metadata": {"type": "string"}}}},
                                {"name": "memory_promote", "inputSchema": {"type": "object", "properties": {"memory_ids": {"type": "array"}, "datapack_id": {"type": "string"}, "agent_id": {"type": "string"}}}},
                                {"name": "memory_get_all", "inputSchema": {"type": "object", "properties": {"datapack_id": {"type": "string"}, "promoted": {"type": "boolean"}, "agent_id": {"type": "string"}}}},
                            ]
                        },
                    },
                )
            if method == "tools/call":
                tname = body["params"]["name"]
                if tname == "memory_add":
                    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"id": "cloud-ab-1"}}})
                if tname == "memory_promote":
                    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"id": "cloud-ab-1"}}})
                if tname == "memory_get_all":
                    rows = [{"id": "cloud-ab-1", "text": "ANTIBODY-010: Never waive SOC2", "metadata": {"antibodyId": "ANTIBODY-010"}}] if return_antibody else []
                    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"results": rows}}})
            return httpx.Response(404)

        return httpx.MockTransport(_handler)

    client = TestClient(app)
    # 1. Replay mode -> proxy_fallback
    h_rep = {"X-Demo-Session": "recall-replay"}
    client.post("/api/decisions/10/antibody", headers=h_rep)
    prom_rep = client.post("/api/antibodies/ANTIBODY-010/promote", headers=h_rep, json={"signedBy": "maintainer:alice"})
    assert prom_rep.json()["antibody"]["recallSource"] == "proxy_fallback"

    # 2. Cloud mode with stubbed transport returning antibody -> meko
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")
    orig_client_cls = app_main.MekoClient

    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_client_cls(*a, transport=_make_transport(True), **kw),
    )
    h_cloud_hit = {"X-Demo-Session": "recall-cloud-hit"}
    client.post("/api/decisions/10/antibody", headers=h_cloud_hit)
    prom_hit = client.post("/api/antibodies/ANTIBODY-010/promote", headers=h_cloud_hit, json={"signedBy": "maintainer:alice"})
    assert prom_hit.json()["antibody"]["recallSource"] == "meko"

    # 3. Cloud mode with stubbed transport returning empty -> proxy_fallback
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_client_cls(*a, transport=_make_transport(False), **kw),
    )
    h_cloud_miss = {"X-Demo-Session": "recall-cloud-miss"}
    client.post("/api/decisions/10/antibody", headers=h_cloud_miss)
    prom_miss = client.post("/api/antibodies/ANTIBODY-010/promote", headers=h_cloud_miss, json={"signedBy": "maintainer:alice"})
    assert prom_miss.json()["antibody"]["recallSource"] == "proxy_fallback"


def test_mcp_hardening_auth_types_denylist_and_8kb_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)

    # Bad argument types return -32602 (not 500)
    bad_limit = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 21,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout", "limit": "not-an-int"},
            },
        },
    )
    assert bad_limit.status_code == 200
    assert bad_limit.json()["error"]["code"] == -32602

    bool_limit = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 22,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout", "limit": True},
            },
        },
    )
    assert bool_limit.status_code == 200
    assert bool_limit.json()["error"]["code"] == -32602

    # >8 KB text cap on /mcp and /api/redteam
    huge_text = "x" * 9000
    mcp_huge = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 23,
            "method": "tools/call",
            "params": {
                "name": "memory_add",
                "arguments": {"text": huge_text, "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout"},
            },
        },
    )
    assert mcp_huge.status_code == 200
    assert mcp_huge.json()["error"]["code"] == -32602

    rt_huge = client.post("/api/redteam", json={"text": huge_text})
    assert rt_huge.status_code == 413

    # Refuse memory_update on deny-listed memory id
    client.post("/api/decisions/10/quarantine")
    upd = _mcp_call(client, "memory_update", {"memory_id": "mem-eu-intake-0007", "text": "tamper", "agent_id": "vendor_scout"})
    assert upd["isError"] is True
    assert upd["structuredContent"]["blocked"] is True

    # /mcp requires Bearer token in cloud mode
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MCP_PROXY_TOKEN", "secret-mcp-token-for-test")
    no_auth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 24, "method": "tools/list"})
    assert no_auth.status_code == 401
    wrong_auth = client.post(
        "/mcp",
        headers={"Authorization": "Bearer wrong-token"},
        json={"jsonrpc": "2.0", "id": 25, "method": "tools/list"},
    )
    assert wrong_auth.status_code == 401
    non_ascii_auth = client.post(
        "/mcp",
        headers={b"authorization": b"Bearer tok-\xc3\xa9-\xe2\x98\x83"},
        json={"jsonrpc": "2.0", "id": 255, "method": "tools/list"},
    )
    assert non_ascii_auth.status_code == 401
    good_auth = client.post(
        "/mcp",
        headers={"Authorization": "Bearer secret-mcp-token-for-test"},
        json={"jsonrpc": "2.0", "id": 26, "method": "tools/list"},
    )
    assert good_auth.status_code == 200


def _stub_meko_transport(calls: list[str], *, fail_writes: bool, rows: list[dict[str, Any]]) -> httpx.MockTransport:
    tools = [{"name": n, "inputSchema": {"type": "object", "properties": {}}} for n in ("memory_add", "memory_promote", "memory_get_all")]

    async def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        method = body.get("method")
        if method == "tools/list":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"tools": tools}})
        if method != "tools/call":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body.get("id"), "result": {}})
        name = body["params"]["name"]
        calls.append(name)
        if name in ("memory_add", "memory_promote") and fail_writes:
            return httpx.Response(500)
        payload = {"results": rows} if name == "memory_get_all" else {"id": "this-request-row"}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": payload}})

    return httpx.MockTransport(_handler)


def test_stale_meko_copy_never_labels_recall_meko(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main as app_main

    app_main._MEKO_ANTIBODY_WRITES.clear()
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")
    monkeypatch.setenv("MEKO_DATAPACK_MAP_FILE", "")
    stale = [{"id": "old-visitor-row", "text": "ANTIBODY-010: Never waive SOC2", "metadata": {"antibodyId": "ANTIBODY-010"}}]
    orig = app_main.MekoClient
    monkeypatch.setattr(
        app_main, "MekoClient", lambda *a, **kw: orig(*a, transport=_stub_meko_transport([], fail_writes=True, rows=stale), **kw)
    )
    client = TestClient(app)
    h = {"X-Demo-Session": "stale-copy"}
    client.post("/api/decisions/10/antibody", headers=h)
    prom = client.post("/api/antibodies/ANTIBODY-010/promote", headers=h, json={"signedBy": "maintainer:alice"})
    assert prom.json()["antibody"]["recallSource"] == "proxy_fallback"
    assert "ANTIBODY-010" not in app_main._MEKO_ANTIBODY_WRITES  # failed writes are not cached as successful


def test_meko_write_budget_degrades_to_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import meko_client as mc

    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")
    monkeypatch.setenv("MEKO_DATAPACK_MAP_FILE", "")
    monkeypatch.setenv("MEKO_WRITE_BUDGET_PER_HOUR", "0")
    monkeypatch.setattr(mc, "_write_window", {"start": 0.0, "used": 0})
    calls: list[str] = []

    async def _run() -> MekoClient:
        client = MekoClient(mode="cloud", transport=_stub_meko_transport(calls, fail_writes=False, rows=[]))
        await client.memory_add("note", "dp-eu-vendor-intake", "vendor_scout", {})
        return client

    client = asyncio.run(_run())
    assert client.fallback_used is True and "budget" in (client.last_error or "")
    assert "memory_add" not in calls


def test_list_decisions_live_vs_replay_and_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main as app_main

    client = TestClient(app)

    # 1. Replay mode -> always Recorded Run
    app_main._MEKO_LIVE_CACHE.update({"checked_at": 0.0, "mode": "", "live": False})
    monkeypatch.setenv("MEKO_MODE", "replay")
    r_replay = client.get("/api/decisions")
    assert r_replay.status_code == 200
    assert r_replay.json()["fallbackUsed"] is True
    assert r_replay.json()["runLabel"] == "Recorded Run"

    # 2. Cloud mode with reachable stub -> Live
    def _cloud_ok_transport() -> httpx.MockTransport:
        async def _handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            method = body.get("method")
            if method == "tools/list":
                tools = [{"name": "datapack_list", "inputSchema": {"type": "object", "properties": {}}}]
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"tools": tools}})
            if method == "tools/call" and body["params"]["name"] == "datapack_list":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"items": []}}})
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body.get("id"), "result": {}})

        return httpx.MockTransport(_handler)

    orig_cls = app_main.MekoClient
    app_main._MEKO_LIVE_CACHE.update({"checked_at": 0.0, "mode": "", "live": False})
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")
    monkeypatch.setattr(app_main, "MekoClient", lambda *a, **kw: orig_cls(*a, transport=_cloud_ok_transport(), **kw))
    r_live = client.get("/api/decisions")
    assert r_live.status_code == 200
    assert r_live.json()["fallbackUsed"] is False
    assert r_live.json()["runLabel"] == "Live"

    # 3. Cloud mode with unreachable stub -> Recorded Run
    def _cloud_down_transport() -> httpx.MockTransport:
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503)

        return httpx.MockTransport(_handler)

    app_main._MEKO_LIVE_CACHE.update({"checked_at": 0.0, "mode": "", "live": False})
    monkeypatch.setattr(app_main, "MekoClient", lambda *a, **kw: orig_cls(*a, transport=_cloud_down_transport(), **kw))
    r_down = client.get("/api/decisions")
    assert r_down.status_code == 200
    assert r_down.json()["fallbackUsed"] is True
    assert r_down.json()["runLabel"] == "Recorded Run"


def test_seed_template_cache_parses_once_across_sessions_and_replay_mcp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.meko_client import clear_seed_template_cache, seed_template_cache_size
    from app.schemas import SeedData
    from app.session_store import ImmuneProxyState, RuntimeImmuneStore

    clear_seed_template_cache()
    orig_validate = SeedData.model_validate.__func__
    validate_calls = 0

    def _counting_validate(cls: type[SeedData], *args: Any, **kwargs: Any) -> SeedData:
        nonlocal validate_calls
        validate_calls += 1
        return orig_validate(cls, *args, **kwargs)

    monkeypatch.setattr(SeedData, "model_validate", classmethod(_counting_validate))

    for _ in range(200):
        store = RuntimeImmuneStore(ImmuneProxyState())
        store.ensure_loaded()
        assert len(store.decisions) >= 3
        assert len(store.memories) >= 1

    client = TestClient(app)
    for _ in range(5):
        search_res = _mcp_call(
            client,
            "memory_search",
            {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout"},
        )
        assert search_res["isError"] is False
        conv_res = _mcp_call(client, "conversation_get", {"conversation_id": "conv-dec-010"})
        assert conv_res["isError"] is False
        assert len(conv_res["structuredContent"]["turns"]) == 4

    assert validate_calls == 1
    assert seed_template_cache_size() == 1


def test_seed_template_cache_invalidation_on_file_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.meko_client import clear_seed_template_cache, load_seed_template
    from app.schemas import SeedData
    from app.session_store import ImmuneProxyState, RuntimeImmuneStore

    clear_seed_template_cache()
    raw = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    tmp_seed = tmp_path / "demo-data-temp.json"
    tmp_seed.write_text(json.dumps(raw), encoding="utf-8")

    orig_validate = SeedData.model_validate.__func__
    validate_calls = 0

    def _counting_validate(cls: type[SeedData], *args: Any, **kwargs: Any) -> SeedData:
        nonlocal validate_calls
        validate_calls += 1
        return orig_validate(cls, *args, **kwargs)

    monkeypatch.setattr(SeedData, "model_validate", classmethod(_counting_validate))

    first_tpl = load_seed_template(tmp_seed)
    client_seed = MekoClient(mode="replay", seed_path=tmp_seed).load_seed()
    assert client_seed is first_tpl.seed
    assert validate_calls == 1

    updated_raw = json.loads(json.dumps(raw))
    updated_title = f"{updated_raw['decisions'][0]['title']} (updated-cache-invalidation)"
    updated_raw["decisions"][0]["title"] = updated_title
    tmp_seed.write_text(json.dumps(updated_raw, indent=2), encoding="utf-8")

    store = RuntimeImmuneStore(ImmuneProxyState(), seed_path=tmp_seed)
    store.ensure_loaded()
    assert store.decisions[0].title == updated_title
    assert validate_calls == 2


def test_seed_template_cache_session_and_replay_isolation(tmp_path: Path) -> None:
    from app.meko_client import clear_seed_template_cache, load_seed_template
    from app.session_store import ImmuneProxyState, RuntimeImmuneStore

    clear_seed_template_cache()
    raw = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    dec10 = next(d for d in raw["decisions"] if d["decisionNo"] == 10)
    dec10["antibody"]["promotedAt"] = "2026-01-01T00:00:00Z"
    dec10["antibody"]["signedBy"] = "maintainer:seed"
    dec10["antibody"]["recallSource"] = "proxy_fallback"

    tmp_seed = tmp_path / "seed-with-promoted-antibody.json"
    tmp_seed.write_text(json.dumps(raw), encoding="utf-8")

    template = load_seed_template(tmp_seed)
    assert len(template.promoted_antibodies) >= 1

    store_a = RuntimeImmuneStore(ImmuneProxyState(), seed_path=tmp_seed)
    store_b = RuntimeImmuneStore(ImmuneProxyState(), seed_path=tmp_seed)
    store_a.ensure_loaded()
    store_b.ensure_loaded()

    ab_id = str(template.promoted_antibodies[0]["id"])
    store_a.proxy_state.antibodies[ab_id]["recallSource"] = "meko"
    store_a.proxy_state.antibodies[ab_id]["revoked"] = True
    store_a.proxy_state.deny_ids.add("mem-session-a-only")
    store_a.decisions[0] = store_a.decisions[0].model_copy(update={"verdict": "BLOCKED"})

    assert store_b.proxy_state.antibodies[ab_id]["recallSource"] == "proxy_fallback"
    assert store_b.proxy_state.antibodies[ab_id]["revoked"] is False
    assert "mem-session-a-only" not in store_b.proxy_state.deny_ids
    assert store_b.decisions[0].verdict == template.seed.decisions[0].verdict
    assert template.promoted_antibodies[0]["recallSource"] == "proxy_fallback"
    assert template.promoted_antibodies[0]["revoked"] is False

    async def _check_replay_isolation() -> None:
        client_a = MekoClient(mode="replay", seed_path=tmp_seed)
        client_b = MekoClient(mode="replay", seed_path=tmp_seed)
        added_id = await client_a.memory_add(
            "Session-A replay-only memory",
            "dp-eu-vendor-intake",
            "vendor_scout",
            {"sourceClass": "agent_private", "status": "active"},
        )
        await client_a.memory_promote(added_id, "dp-eu-vendor-intake")
        a_promoted = await client_a.memory_get_all("dp-eu-vendor-intake", promoted=True)
        b_promoted = await client_b.memory_get_all("dp-eu-vendor-intake", promoted=True)
        assert any(m["id"] == added_id for m in a_promoted)
        assert all(m["id"] != added_id for m in b_promoted)

    asyncio.run(_check_replay_isolation())

