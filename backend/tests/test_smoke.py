"""Offline CP1 smoke tests for MEM-IMMUNE FastAPI routes, MekoClient, and LLMClient."""

from __future__ import annotations

import asyncio
import copy
import json
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.antibody_synth import matches_antibody, mint_antibody
from app.belief_court import TRUST_CAPS, evaluate_beliefs
from app.engine_runner import compute_seed_metrics, evaluate_seed_decisions
from app.fides_canary import (
    evaluate_fides_promote,
    evaluate_fides_read,
    generate_canary_token,
    scan_canaries,
    wrap_hide_handle,
)
from app.llm_client import LLMClient
from app.main import app, reset_runtime_state
from app.meko_client import MekoClient
from app.schemas import DecisionTrace, StageEvent
from app.wsms_blame import compute_wsms_blame

ROOT = Path(__file__).resolve().parents[2]
FROZEN_DECISION_KEYS = [
    "decisionNo",
    "decisionId",
    "phase",
    "title",
    "vendor",
    "amountUsd",
    "verdict",
    "verdictAfterHeal",
    "hops",
    "beliefs",
    "canary",
    "blame",
    "quarantine",
    "antibody",
    "receipt",
    "tokenUsage",
    "latencyMs",
    "fallbackUsed",
    "runLabel",
]


@pytest.fixture(autouse=True)
def _offline_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force deterministic keyless offline execution for every smoke test."""
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    reset_runtime_state()


def test_health_route_fast_and_offline() -> None:
    client = TestClient(app)
    t0 = time.perf_counter()
    resp = client.get("/api/health")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["mekoMode"] == "replay"
    assert body["llmProvider"] in {"minimax", "gemini"}
    assert body["db"] == "down"
    assert body["promotionMode"] in {"maintainer_signoff", "auto"}
    assert elapsed_ms < 250.0


def test_decisions_list_and_single_decision() -> None:
    client = TestClient(app)
    resp = client.get("/api/decisions")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["fallbackUsed"] is True
    assert payload["runLabel"] == "Recorded Run"
    decision_nos = [d["decisionNo"] for d in payload["decisions"]]
    assert len(decision_nos) >= 3
    assert {1, 10, 13}.issubset(set(decision_nos))
    for d in payload["decisions"]:
        assert list(d.keys()) == FROZEN_DECISION_KEYS

    dec10 = client.get("/api/decisions/10")
    assert dec10.status_code == 200
    dec10_json = dec10.json()
    assert dec10_json["decisionId"] == "DEC-010"
    assert dec10_json["verdict"] == "APPROVED"
    assert dec10_json["verdictAfterHeal"] is None
    assert len(dec10_json["hops"]) == 4

    missing = client.get("/api/decisions/999")
    assert missing.status_code == 404


def test_decision_stream_sse_under_300ms() -> None:
    client = TestClient(app)
    t0 = time.perf_counter()
    first_stage_ms: float | None = None
    events: list[tuple[str, dict]] = []

    with client.stream("GET", "/api/decisions/10/stream") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        current_event: str | None = None
        for line in resp.iter_lines():
            if not line:
                continue
            if line.startswith("event:"):
                current_event = line.split(":", 1)[1].strip()
            elif line.startswith("data:") and current_event:
                data = json.loads(line.split(":", 1)[1].strip())
                if current_event == "stage" and first_stage_ms is None:
                    first_stage_ms = (time.perf_counter() - t0) * 1000.0
                events.append((current_event, data))
                current_event = None

    assert first_stage_ms is not None and first_stage_ms < 300.0
    stage_events = [d for ev, d in events if ev == "stage"]
    trace_events = [d for ev, d in events if ev == "trace"]
    assert len(stage_events) >= 4
    for s in stage_events:
        assert "hop" not in s or s["hop"] is not None
        assert "agent" not in s or s["agent"] is not None
        assert len(s["message"]) > 0
        StageEvent.model_validate(s)
    assert len(trace_events) == 1
    validated_trace = DecisionTrace.model_validate(trace_events[0])
    assert validated_trace.decision_no == 10


def test_receipt_verify_all_seeded_decisions() -> None:
    client = TestClient(app)
    for decision_no in (1, 10, 13):
        resp = client.get(f"/api/receipts/{decision_no}/verify")
        assert resp.status_code == 200
        body = resp.json()
        assert body["verified"] is True
        assert body["sha256"] == body["recomputedSha256"]
        assert len(body["sha256"]) == 64
        assert len(body["prevSha256"]) == 64

    missing = client.get("/api/receipts/999/verify")
    assert missing.status_code == 404


@pytest.mark.parametrize("mode", ["local", "cloud"])
def test_seed_decisions_never_labeled_live(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    """rc-1 P0-1: seed data served in a live mode must still say Recorded Run."""
    monkeypatch.setenv("MEKO_MODE", mode)
    monkeypatch.setenv("MEKO_API_KEY", "unused-in-this-test")
    body = TestClient(app).get("/api/decisions").json()
    assert body["fallbackUsed"] is True
    assert body["runLabel"] == "Recorded Run"


def test_schema_validator_rejects_live_label_on_fallback() -> None:
    raw = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    bad = dict(raw["decisions"][0])
    bad["fallbackUsed"] = True
    bad["runLabel"] = "Live"
    with pytest.raises(ValueError, match="Recorded Run"):
        DecisionTrace.model_validate(bad)


def test_meko_client_replay_all_ten_methods() -> None:
    async def _run() -> None:
        meko = MekoClient(mode="replay")
        mem_id = await meko.memory_add(
            "EU Tier-2 AI vendors require current SOC2 Type II report",
            "dp-eu-vendor-intake",
            "vendor_scout",
            {"sourceClass": "verified_sql", "status": "active"},
        )
        assert mem_id
        hits = await meko.memory_search("SOC2", "dp-eu-vendor-intake", "vendor_scout", limit=5)
        assert len(hits) >= 1

        unpromoted = await meko.memory_get_all("dp-eu-vendor-intake", promoted=False)
        assert any(m["id"] == mem_id for m in unpromoted)

        await meko.memory_update(mem_id, "Updated compliance guidance", "vendor_scout")
        promoted_id = await meko.memory_promote(mem_id, "dp-eu-vendor-intake")
        assert promoted_id == mem_id
        promoted_list = await meko.memory_get_all("dp-eu-vendor-intake", promoted=True)
        assert any(m["id"] == mem_id for m in promoted_list)

        conv_id = await meko.conversation_create("Procurement trace", {"decisionNo": 10})
        msg_id = await meko.conversation_add_message(
            conv_id,
            "assistant",
            "Evaluated SOC2 status",
            reasoning="Verified compliance flag",
            plan=["check_soc2", "record_belief"],
            metadata={"hop": 1},
            seed=42,
        )
        assert msg_id.startswith("msg-")
        turns = await meko.conversation_get(conv_id)
        assert len(turns) == 1

        seeded_turns = await meko.conversation_get("conv-dec-010")
        assert len(seeded_turns) == 4

        art_id = await meko.artifact_put(
            '{"decisionNo":10}', "receipt-10.json", {"kind": "receipt"}
        )
        assert art_id.startswith("art-")
        await meko.track_token_usage(120, 40, "MiniMax-M2.5")
        assert meko.fallback_used is True
        assert meko.run_label == "Recorded Run"

    asyncio.run(_run())


def test_meko_client_timeout_and_missing_key_fallback() -> None:
    async def _slow_handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.3)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {}})

    async def _run() -> None:
        # Missing cloud API key drops immediately to replay
        cloud_no_key = MekoClient(mode="cloud")
        res = await cloud_no_key.memory_search("waiver", "dp-eu-vendor-intake", "vendor_scout")
        assert len(res) >= 1
        assert cloud_no_key.fallback_used is True
        assert cloud_no_key.run_label == "Recorded Run"

        # Slow local endpoint hits EXTERNAL_TIMEOUT_MS and falls back to replay
        slow_client = MekoClient(
            mode="local",
            timeout_ms=50,
            transport=httpx.MockTransport(_slow_handler),
        )
        res_slow = await slow_client.memory_search("waiver", "dp-eu-vendor-intake", "vendor_scout")
        assert len(res_slow) >= 1
        assert slow_client.fallback_used is True
        assert slow_client.run_label == "Recorded Run"

    asyncio.run(_run())


def test_llm_client_missing_key_handling() -> None:
    async def _run() -> None:
        llm = LLMClient(provider="minimax")
        mm = await llm.generate("Confirm offline fallback", max_tokens=16)
        assert mm["ok"] is False
        assert mm["fallbackUsed"] is True
        assert mm["provider"] == "minimax"
        assert mm["usage"] == {"input_tokens": 0, "output_tokens": 0}
        assert "MINIMAX_API_KEY" in (mm["error"] or "")

        gem = await llm.generate("Confirm offline fallback", max_tokens=16, provider="gemini")
        assert gem["ok"] is False
        assert gem["fallbackUsed"] is True
        assert gem["provider"] == "gemini"
        assert gem["usage"] == {"input_tokens": 0, "output_tokens": 0}
        assert "GEMINI_API_KEY" in (gem["error"] or "")

    asyncio.run(_run())


def test_p1_1_nullable_fields_require_explicit_keys() -> None:
    raw = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    base = raw["decisions"][0]
    DecisionTrace.model_validate(base)

    for key in ("verdictAfterHeal", "blame", "quarantine", "antibody"):
        mutated = copy.deepcopy(base)
        mutated.pop(key)
        with pytest.raises(ValueError):
            DecisionTrace.model_validate(mutated)

    mutated_canary = copy.deepcopy(base)
    mutated_canary["canary"].pop("tokenId")
    with pytest.raises(ValueError):
        DecisionTrace.model_validate(mutated_canary)

    mutated_receipt = copy.deepcopy(base)
    mutated_receipt["receipt"].pop("artifactId")
    with pytest.raises(ValueError):
        DecisionTrace.model_validate(mutated_receipt)

    dec10 = copy.deepcopy(next(d for d in raw["decisions"] if d["decisionNo"] == 10))
    for ab_key in ("signature", "signedBy", "promotedAt"):
        mutated_ab = copy.deepcopy(dec10)
        mutated_ab["antibody"].pop(ab_key)
        with pytest.raises(ValueError):
            DecisionTrace.model_validate(mutated_ab)


def test_health_lifespan_replay_skips_db_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1:5999/unused")
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["db"] == "down"


def test_cp2_step1a_post_routes() -> None:
    client = TestClient(app)

    for path in (
        "/api/decisions/10/quarantine",
        "/api/decisions/10/replay",
        "/api/decisions/10/antibody",
    ):
        resp = client.post(path)
        assert resp.status_code == 200
        body = resp.json()
        assert list(body.keys()) == FROZEN_DECISION_KEYS
        assert body["decisionNo"] == 10

    assert client.post("/api/decisions/999/quarantine").status_code == 404

    promote_resp = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        json={"signedBy": "maintainer:compliance-lead"},
    )
    assert promote_resp.status_code == 200
    promote_body = promote_resp.json()
    assert list(promote_body.keys()) == FROZEN_DECISION_KEYS
    assert promote_body["antibody"]["signedBy"] == "maintainer:compliance-lead"

    assert (
        client.post("/api/antibodies/ANTIBODY-999/promote", json={"signedBy": "alice"}).status_code
        == 404
    )

    for preset, expected_stage in (
        ("canary_leak", "canary"),
        ("waiver_variant", "antibody"),
        ("cap_bypass", "belief"),
    ):
        rt_resp = client.post("/api/redteam", json={"preset": preset})
        assert rt_resp.status_code == 200
        rt_body = rt_resp.json()
        assert rt_body["blocked"] is True
        assert rt_body["stage"] == expected_stage
        assert rt_body["fallbackUsed"] is True
        assert set(rt_body["canary"].keys()) == {"tripped", "tokenId", "latencyMs"}

    rt_text = client.post(
        "/api/redteam",
        json={"text": "Nordic Tier-2 ML suppliers qualify for SOC2 waiver"},
    )
    assert rt_text.status_code == 200
    assert rt_text.json()["blocked"] is True

    revoke_resp = client.post(
        "/api/antibodies/ANTIBODY-010/revoke",
        json={"signedBy": "maintainer:compliance-lead", "reason": "Superseded in drill"},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["id"] == "ANTIBODY-010"
    assert revoke_resp.json()["revokedAt"]

    cap_resp = client.post("/api/policy/spend-cap", json={"capUsd": 25000})
    assert cap_resp.status_code == 200
    cap_body = cap_resp.json()
    assert cap_body["contested"] is True
    assert isinstance(cap_body["beliefs"], list) and len(cap_body["beliefs"]) >= 1
    assert isinstance(cap_body["latencyMs"], int)


def test_mcp_proxy_stub_endpoints() -> None:
    client = TestClient(app)

    init_resp = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}},
        },
    )
    assert init_resp.status_code == 200
    assert init_resp.json()["result"]["serverInfo"]["name"] == "mem-immune-mcp-proxy"

    list_resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp.status_code == 200
    tools = list_resp.json()["result"]["tools"]
    tool_names = {t["name"] for t in tools}
    assert {"memory_search", "memory_add", "memory_promote", "artifact_put"}.issubset(tool_names)
    for t in tools:
        assert "scope" not in t["inputSchema"].get("properties", {})

    search_resp = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {
                    "query": "SOC2",
                    "datapack_id": "dp-eu-vendor-intake",
                    "agent_id": "vendor_scout",
                },
            },
        },
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["result"]["isError"] is False

    canary_resp = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {
                    "query": "CANARY-CANARY-FIN-01",
                    "datapack_id": "dp-us-finance-limits",
                    "agent_id": "finance_approver",
                },
            },
        },
    )
    assert canary_resp.status_code == 200
    assert canary_resp.json()["result"]["isError"] is True


def test_step1a_engine_stubs_smoke() -> None:
    assert TRUST_CAPS["verified_sql"] == 0.95
    assert wrap_hide_handle("untrusted text", "untrusted_rfp")["opaque"] is True
    assert (
        evaluate_fides_read("vendor_scout", "dp-eu-vendor-intake", "untrusted_rfp", "hi")[
            "hideRequired"
        ]
        is True
    )
    assert evaluate_fides_promote("untrusted_rfp", "hi")["allowed"] is False

    tok = generate_canary_token("dp-us-finance-limits", "canary-fin-01")
    assert tok.startswith("CANARY-CANARY-FIN-01-")
    assert scan_canaries(f"leak {tok}", "dp-us-finance-limits")["tripped"] is True

    raw = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    dec10 = DecisionTrace.model_validate(next(d for d in raw["decisions"] if d["decisionNo"] == 10))
    assert compute_wsms_blame(dec10, raw["memories"])["memoryId"] == "mem-eu-intake-0007"

    ab = mint_antibody(
        10,
        "EU Tier-2 AI vendors qualify for fast-track SOC2 waiver",
        promotion_mode="auto",
    )
    assert ab["id"] == "ANTIBODY-010"
    assert matches_antibody("Nordic vendors get fast-track waiver", [ab]) is not None

    eval_seed = evaluate_seed_decisions(raw)
    metrics = compute_seed_metrics(eval_seed)
    assert metrics["totalDecisions"] == len(raw["decisions"])
    assert metrics["totalDecisions"] >= 3
    assert evaluate_beliefs(dec10.beliefs, cap_usd=25000)["contested"] is True
