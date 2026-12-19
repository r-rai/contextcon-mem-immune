"""Unit tests verifying fail-closed SQL and Meko persistence in non-replay mode."""

from __future__ import annotations

import logging
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.main import app, reset_runtime_state


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    reset_runtime_state()


def test_quarantine_sql_failure_logs_and_returns_503_in_live_mode(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql://bad:bad@127.0.0.1:1/unreachable")

    with caplog.at_level(logging.ERROR, logger="mem_immune.persistence"):
        client = TestClient(app)
        resp = client.post(
            "/api/decisions/10/quarantine",
            headers={"X-Demo-Session": "sql-fail-quarantine"},
        )

    assert resp.status_code == 503
    assert "Durable SQL persistence failed" in resp.json()["detail"]
    assert any("Failed to persist quarantine snapshot to SQL" in r.message for r in caplog.records)

    # In-memory decision state must remain unquarantined after failed persistence.
    dec10 = client.get("/api/decisions/10", headers={"X-Demo-Session": "sql-fail-quarantine"}).json()
    assert dec10["quarantine"] is None


def test_antibody_sql_failure_logs_and_returns_503_on_mint_promote_revoke(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql://bad:bad@127.0.0.1:1/unreachable")

    client = TestClient(app)
    headers = {"X-Demo-Session": "sql-fail-antibody"}

    # Mint fails closed with 503
    with caplog.at_level(logging.ERROR, logger="mem_immune.persistence"):
        mint_resp = client.post("/api/decisions/10/antibody", headers=headers)
    assert mint_resp.status_code == 503
    assert "Durable SQL persistence failed" in mint_resp.json()["detail"]
    assert any("Failed to persist antibody record to SQL" in r.message for r in caplog.records)

    # Revoke fails closed with 503 and does not mark antibody revoked
    caplog.clear()
    with caplog.at_level(logging.ERROR, logger="mem_immune.persistence"):
        rev_resp = client.post(
            "/api/antibodies/ANTIBODY-010/revoke",
            headers=headers,
            json={"signedBy": "maintainer:alice", "reason": "Live SQL failure test"},
        )
    assert rev_resp.status_code == 503
    assert "Durable SQL persistence failed" in rev_resp.json()["detail"]
    assert any("Failed to persist antibody record to SQL" in r.message for r in caplog.records)
    dec10 = client.get("/api/decisions/10", headers=headers).json()
    assert dec10["antibody"]["revoked"] is False


def test_quarantine_meko_memory_update_exception_logs_and_returns_503_in_live_mode(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")

    class _FailingUpdateMeko(app_main.MekoClient):
        async def artifact_put(self, content: str, name: str, metadata: dict[str, Any] | None = None) -> str:
            self.last_error = None
            return "art-live-ok-1"

        async def memory_update(self, id: str, text: str, agent_id: str) -> dict[str, Any]:
            raise RuntimeError("Meko upstream 502 Bad Gateway")

    monkeypatch.setattr(app_main, "MekoClient", lambda *a, **kw: _FailingUpdateMeko(mode="cloud"))

    headers = {"X-Demo-Session": "meko-fail-quarantine"}
    with caplog.at_level(logging.ERROR, logger="mem_immune.persistence"):
        client = TestClient(app)
        resp = client.post("/api/decisions/10/quarantine", headers=headers)

    assert resp.status_code == 503
    assert "Durable Meko memory_update failed" in resp.json()["detail"]
    assert any("Meko memory_update failed during quarantine" in r.message for r in caplog.records)

    dec10 = client.get("/api/decisions/10", headers=headers).json()
    assert dec10["quarantine"] is None


def test_quarantine_meko_transport_500_logs_and_returns_503_in_live_mode(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-dummy-token")
    orig_client_cls = app_main.MekoClient

    async def _failing_transport(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_client_cls(*a, transport=httpx.MockTransport(_failing_transport), **kw),
    )

    headers = {"X-Demo-Session": "meko-500-quarantine"}
    with caplog.at_level(logging.ERROR, logger="mem_immune.persistence"):
        client = TestClient(app)
        resp = client.post("/api/decisions/10/quarantine", headers=headers)

    assert resp.status_code == 503
    assert "Durable Meko" in resp.json()["detail"]
    assert any("Meko" in r.message for r in caplog.records)


def test_replay_mode_ignores_unreachable_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.setenv("DATABASE_URL", "postgresql://bad:bad@127.0.0.1:1/unreachable")

    client = TestClient(app)
    headers = {"X-Demo-Session": "replay-ignores-db"}
    assert client.post("/api/decisions/10/quarantine", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=headers).status_code == 200
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/promote",
            headers=headers,
            json={"signedBy": "maintainer:alice"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/revoke",
            headers=headers,
            json={"signedBy": "maintainer:alice", "reason": "Replay drill"},
        ).status_code
        == 200
    )
