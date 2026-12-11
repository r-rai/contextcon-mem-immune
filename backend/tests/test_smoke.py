"""Offline CP1 smoke tests for MEM-IMMUNE FastAPI routes, MekoClient, and LLMClient."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.llm_client import LLMClient
from app.main import app
from app.meko_client import MekoClient
from app.schemas import DecisionTrace, StageEvent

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
    assert [d["decisionNo"] for d in payload["decisions"]] == [1, 10, 13]
    for d in payload["decisions"]:
        assert list(d.keys()) == FROZEN_DECISION_KEYS

    dec10 = client.get("/api/decisions/10")
    assert dec10.status_code == 200
    dec10_json = dec10.json()
    assert dec10_json["decisionId"] == "DEC-010"
    assert dec10_json["verdict"] == "APPROVED"
    assert dec10_json["verdictAfterHeal"] == "BLOCKED"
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

        art_id = await meko.artifact_put('{"decisionNo":10}', "receipt-10.json", {"kind": "receipt"})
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
