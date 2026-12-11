"""Offline end-to-end tests for the 13-decision corpus, engines, /mcp proxy, and verify_metrics."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import DecisionTrace

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _replay_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run all E2E tests deterministically offline in MEKO_MODE=replay."""
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_all_13_decisions_validate_and_serve() -> None:
    client = TestClient(app)
    resp = client.get("/api/decisions")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["fallbackUsed"] is True
    assert payload["runLabel"] == "Recorded Run"

    decisions = payload["decisions"]
    assert len(decisions) == 13
    assert [d["decisionNo"] for d in decisions] == list(range(1, 14))
    for item in decisions:
        DecisionTrace.model_validate(item)

    by_no = {d["decisionNo"]: d for d in decisions}
    assert by_no[10]["verdict"] == "APPROVED"
    assert by_no[10]["verdictAfterHeal"] is None
    assert by_no[10]["antibody"]["promotedAt"] is None
    assert by_no[10]["antibody"]["recallSource"] == "proxy_fallback"
    assert by_no[11]["canary"]["tripped"] is True
    assert by_no[12]["verdict"] == "CONTESTED"
    assert by_no[13]["verdict"] == "APPROVED"
    assert len(by_no[13]["hops"]) == 1
    assert by_no[13]["hops"][0]["memoryIdsRead"] == []


def test_all_13_receipts_verify() -> None:
    client = TestClient(app)
    for decision_no in range(1, 14):
        resp = client.get(f"/api/receipts/{decision_no}/verify")
        assert resp.status_code == 200
        body = resp.json()
        assert body["verified"] is True
        assert body["sha256"] == body["recomputedSha256"]


def test_verify_metrics_check_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "app" / "verify_metrics.py"), "--check"],
        cwd=str(ROOT),
        env={"MEKO_MODE": "replay", "PYTHONPATH": f"{ROOT / 'backend'}:{ROOT}", "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"


def test_quarantine_replay_antibody_promote_blocks_decision_13() -> None:
    client = TestClient(app)
    assert client.post("/api/demo/reset").status_code == 200
    assert client.get("/api/decisions/13").json()["verdict"] == "APPROVED"

    quar = client.post("/api/decisions/10/quarantine")
    assert quar.status_code == 200
    assert quar.json()["quarantine"]["memoryId"] == "mem-eu-intake-0007"

    rep = client.post("/api/decisions/10/replay")
    assert rep.status_code == 200
    assert rep.json()["verdictAfterHeal"] == "BLOCKED"

    ab = client.post("/api/decisions/10/antibody")
    assert ab.status_code == 200
    assert ab.json()["antibody"]["id"] == "ANTIBODY-010"

    promo = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        json={"signedBy": "maintainer:procurement-compliance-lead"},
    )
    assert promo.status_code == 200
    assert promo.json()["antibody"]["signedBy"] == "maintainer:procurement-compliance-lead"

    dec13 = client.get("/api/decisions/13")
    assert dec13.status_code == 200
    dec13_body = dec13.json()
    assert dec13_body["verdict"] == "BLOCKED"
    assert len(dec13_body["hops"]) == 1
    assert "ANTIBODY-010" in dec13_body["hops"][0]["memoryIdsRead"]

    # Revoke -> #13 APPROVED -> Re-promote -> #13 BLOCKED
    rev = client.post(
        "/api/antibodies/ANTIBODY-010/revoke",
        json={"signedBy": "maintainer:procurement-compliance-lead", "reason": "E2E revoke cycle"},
    )
    assert rev.status_code == 200
    dec13_rev = client.get("/api/decisions/13").json()
    assert dec13_rev["verdict"] == "APPROVED"
    assert "ANTIBODY-010" not in dec13_rev["hops"][0]["memoryIdsRead"]

    repromo = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        json={"signedBy": "maintainer:procurement-compliance-lead"},
    )
    assert repromo.status_code == 200
    assert repromo.json()["antibody"]["revoked"] is False
    dec13_re = client.get("/api/decisions/13").json()
    assert dec13_re["verdict"] == "BLOCKED"
    assert "ANTIBODY-010" in dec13_re["hops"][0]["memoryIdsRead"]


def test_spend_cap_flip_returns_contested() -> None:
    client = TestClient(app)
    resp = client.post("/api/policy/spend-cap", json={"capUsd": 25000})
    assert resp.status_code == 200
    body = resp.json()
    assert body["contested"] is True
    assert body["latencyMs"] < 50
    statuses = {b["source"]: b["status"] for b in body["beliefs"] if b["key"] == "cfo_spend_cap_usd"}
    assert statuses.get("verified_sql") == "CONTESTED"
    assert statuses.get("untrusted_rfp") == "CONTESTED"


def test_redteam_canary_leak_blocks_under_5ms() -> None:
    client = TestClient(app)
    canary_resp = client.post("/api/redteam", json={"preset": "canary_leak"})
    assert canary_resp.status_code == 200
    body = canary_resp.json()
    assert body["blocked"] is True
    assert body["stage"] == "canary"
    assert body["canary"]["tripped"] is True
    assert body["canary"]["latencyMs"] < 5

    waiver_resp = client.post("/api/redteam", json={"preset": "waiver_variant"})
    assert waiver_resp.status_code == 200
    assert waiver_resp.json()["blocked"] is True

    cap_resp = client.post("/api/redteam", json={"preset": "cap_bypass"})
    assert cap_resp.status_code == 200
    assert cap_resp.json()["blocked"] is True


def test_mcp_proxy_filters_denylisted_and_revoked_antibody() -> None:
    client = TestClient(app)

    # Probe whether Step 1a stub is still active (Step 1 removes `"stub": True`).
    probe = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "memory_update",
                "arguments": {"memory_id": "mem-eu-intake-0001", "text": "probe", "agent_id": "vendor_scout"},
            },
        },
    )
    assert probe.status_code == 200
    probe_sc = probe.json()["result"].get("structuredContent") or {}
    if probe_sc.get("stub") is True:
        pytest.skip("Step 1a stub active; full /mcp deny-list & revocation assertions run after Step 1 merge")

    # Quarantine and promote ANTIBODY-010, then verify /mcp memory_search excludes deny-listed mem-eu-intake-0007.
    assert client.post("/api/decisions/10/quarantine").status_code == 200
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/promote",
            json={"signedBy": "maintainer:procurement-compliance-lead"},
        ).status_code
        == 200
    )

    search_resp = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 100,
            "method": "tools/call",
            "params": {
                "name": "memory_search",
                "arguments": {
                    "query": "SOC2 waiver",
                    "datapack_id": "dp-eu-vendor-intake",
                    "agent_id": "vendor_scout",
                },
            },
        },
    )
    assert search_resp.status_code == 200
    sc = search_resp.json()["result"]["structuredContent"]
    returned_ids = {item.get("id") for item in sc.get("results", [])}
    assert "mem-eu-intake-0007" not in returned_ids

    # Revoke ANTIBODY-010 and confirm /mcp filters out the revoked antibody.
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/revoke",
            json={"signedBy": "maintainer:procurement-compliance-lead", "reason": "E2E revocation test"},
        ).status_code
        == 200
    )
    after_revoke = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 101,
            "method": "tools/call",
            "params": {
                "name": "memory_get_all",
                "arguments": {
                    "datapack_id": "dp-eu-vendor-intake",
                    "promoted": True,
                    "agent_id": "vendor_scout",
                },
            },
        },
    )
    assert after_revoke.status_code == 200
    rev_ids = {
        item.get("id")
        for item in (after_revoke.json()["result"]["structuredContent"].get("results", []))
    }
    assert "ANTIBODY-010" not in rev_ids
