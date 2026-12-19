"""Authentication and public demo sandboxing tests for mutating /api/* endpoints."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.main import app, reset_runtime_state
from app.meko_client import MekoClient
from app.session_store import session_manager

MUTATING_ENDPOINTS: list[tuple[str, dict[str, Any] | None]] = [
    ("/api/demo/reset", None),
    ("/api/decisions/10/quarantine", None),
    ("/api/decisions/10/replay", None),
    ("/api/decisions/10/antibody", None),
    ("/api/antibodies/ANTIBODY-010/promote", {"signedBy": "maintainer:forged-claim"}),
    ("/api/antibodies/ANTIBODY-010/revoke", {"signedBy": "maintainer:forged-claim", "reason": "Drill"}),
    ("/api/policy/spend-cap", {"capUsd": 999999}),
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("API_ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("API_ADMIN_ACTOR", raising=False)
    monkeypatch.delenv("MCP_PROXY_TOKEN", raising=False)
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("PROMOTION_MODE", "maintainer_signoff")
    app.state.db_up = False
    reset_runtime_state()


@pytest.mark.parametrize("mode", ["cloud", "local"])
def test_unauthenticated_without_demo_session_returns_401_and_no_side_effects(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("MEKO_MODE", mode)
    monkeypatch.setenv("MCP_PROXY_TOKEN", "operator-secret-token")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1:5999/unused")
    app.state.db_up = True

    sql_calls: list[str] = []
    meko_modes: list[str | None] = []
    orig_meko = app_main.MekoClient

    monkeypatch.setattr(app_main, "_persist_quarantine_sql", lambda row: sql_calls.append("quarantine_sql"))
    monkeypatch.setattr(app_main, "_persist_antibody_sql", lambda dno, ab: sql_calls.append("antibody_sql"))
    monkeypatch.setattr(app_main, "evaluate_beliefs_sql", lambda *a, **kw: sql_calls.append("beliefs_sql"))
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: (meko_modes.append(kw.get("mode")), orig_meko(*a, **kw))[1],
    )

    # Pre-load default session and snapshot its state to ensure zero mutations
    session_manager.default.store.ensure_loaded()
    _, dec10_before = session_manager.default.store.get_decision(10)
    assert dec10_before is not None
    snapshot_before = dec10_before.model_dump(mode="json", by_alias=True)

    client = TestClient(app)
    for path, payload in MUTATING_ENDPOINTS:
        resp = client.post(path, json=payload) if payload is not None else client.post(path)
        assert resp.status_code == 401, f"{mode} {path} expected 401, got {resp.status_code}"

        # Whitespace-only X-Demo-Session is also rejected
        resp_blank = (
            client.post(path, json=payload, headers={"X-Demo-Session": "   "})
            if payload is not None
            else client.post(path, headers={"X-Demo-Session": "   "})
        )
        assert resp_blank.status_code == 401, f"{mode} {path} blank session expected 401"

    assert sql_calls == []
    assert meko_modes == []
    _, dec10_after = session_manager.default.store.get_decision(10)
    assert dec10_after is not None
    assert dec10_after.model_dump(mode="json", by_alias=True) == snapshot_before


@pytest.mark.parametrize("mode", ["cloud", "local"])
def test_fail_closed_when_no_admin_token_configured(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("MEKO_MODE", mode)
    client = TestClient(app)

    # Empty env vars must NEVER authenticate a bearer token
    for bad_auth in ("Bearer ", "Bearer any-token", "Basic dXNlcjpwYXNz", ""):
        resp = client.post(
            "/api/policy/spend-cap",
            json={"capUsd": 25000},
            headers={"Authorization": bad_auth, "X-Demo-Session": "visitor-sandbox-1"},
        )
        assert resp.status_code == 401, f"Expected 401 for Authorization={bad_auth!r} in mode={mode}"

    # Without Authorization and without X-Demo-Session -> 401
    assert client.post("/api/demo/reset").status_code == 401


@pytest.mark.parametrize("mode", ["cloud", "local"])
def test_invalid_bearer_token_rejected_even_with_demo_session(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("MEKO_MODE", mode)
    monkeypatch.setenv("API_ADMIN_TOKEN", "correct-admin-token")
    client = TestClient(app)

    resp = client.post(
        "/api/decisions/10/quarantine",
        headers={
            "Authorization": "Bearer wrong-admin-token",
            "X-Demo-Session": "visitor-sandbox-2",
        },
    )
    assert resp.status_code == 401


@pytest.mark.parametrize("mode", ["cloud", "local"])
def test_public_demo_session_sandboxed_to_in_memory_replay(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("MEKO_MODE", mode)
    monkeypatch.setenv("MCP_PROXY_TOKEN", "operator-secret-token")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1:5999/unused")
    app.state.db_up = True

    sql_calls: list[str] = []
    instantiated_modes: list[str] = []
    orig_meko = app_main.MekoClient

    def _spy_meko(*args: Any, **kwargs: Any) -> MekoClient:
        inst = orig_meko(*args, **kwargs)
        instantiated_modes.append(inst.configured_mode)
        return inst

    monkeypatch.setattr(app_main, "_persist_quarantine_sql", lambda row: sql_calls.append("quarantine_sql"))
    monkeypatch.setattr(app_main, "_persist_antibody_sql", lambda dno, ab: sql_calls.append("antibody_sql"))
    monkeypatch.setattr(app_main, "evaluate_beliefs_sql", lambda *a, **kw: sql_calls.append("beliefs_sql"))
    monkeypatch.setattr(app_main, "MekoClient", _spy_meko)

    session_manager.default.store.ensure_loaded()
    _, default_before = session_manager.default.store.get_decision(10)
    assert default_before is not None
    default_snapshot = default_before.model_dump(mode="json", by_alias=True)

    client = TestClient(app)
    headers = {"X-Demo-Session": "public-visitor-tab-42"}

    assert client.post("/api/demo/reset", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/quarantine", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/replay", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=headers).status_code == 200

    prom = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        headers=headers,
        json={"signedBy": "maintainer:spoofed-ciso"},
    )
    assert prom.status_code == 200
    assert prom.json()["antibody"]["signedBy"] == "demo-visitor"
    assert prom.json()["antibody"]["recallSource"] == "proxy_fallback"
    assert client.get("/api/decisions/13", headers=headers).json()["verdict"] == "BLOCKED"

    rev = client.post(
        "/api/antibodies/ANTIBODY-010/revoke",
        headers=headers,
        json={"signedBy": "maintainer:spoofed-ciso", "reason": "Demo revoke"},
    )
    assert rev.status_code == 200
    dec10_rev = client.get("/api/decisions/10", headers=headers).json()
    assert dec10_rev["antibody"]["signedBy"] == "demo-visitor"
    assert dec10_rev["antibody"]["revoked"] is True

    cap = client.post("/api/policy/spend-cap", headers=headers, json={"capUsd": 25000})
    assert cap.status_code == 200
    assert cap.json()["contested"] is True

    # Zero SQL writes and every MekoClient was forced to replay mode
    assert sql_calls == []
    assert instantiated_modes and all(m == "replay" for m in instantiated_modes)

    # Shared default session was never modified
    _, default_after = session_manager.default.store.get_decision(10)
    assert default_after is not None
    assert default_after.model_dump(mode="json", by_alias=True) == default_snapshot
    assert client.get("/api/decisions/13").json()["verdict"] == "APPROVED"


@pytest.mark.parametrize("token_env", ["API_ADMIN_TOKEN", "MCP_PROXY_TOKEN"])
def test_authenticated_bearer_persists_with_server_derived_attribution(
    monkeypatch: pytest.MonkeyPatch, token_env: str
) -> None:
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv(token_env, "verified-operator-token")
    monkeypatch.setenv("API_ADMIN_ACTOR", "maintainer:verified-ops")

    sql_calls: list[tuple[str, Any]] = []
    instantiated_modes: list[str] = []
    orig_meko = app_main.MekoClient

    def _spy_meko(*args: Any, **kwargs: Any) -> MekoClient:
        inst = orig_meko(*args, **kwargs)
        instantiated_modes.append(inst.configured_mode)
        return inst

    monkeypatch.setattr(
        app_main,
        "_persist_quarantine_sql",
        lambda row: sql_calls.append(("quarantine_sql", row["memory_id"])),
    )
    monkeypatch.setattr(
        app_main,
        "_persist_antibody_sql",
        lambda dno, ab: sql_calls.append(("antibody_sql", ab.get("signedBy"))),
    )
    monkeypatch.setattr(app_main, "MekoClient", _spy_meko)

    client = TestClient(app)
    auth_headers = {"Authorization": "Bearer verified-operator-token"}

    assert client.post("/api/demo/reset", headers=auth_headers).status_code == 200
    assert client.post("/api/decisions/10/quarantine", headers=auth_headers).status_code == 200
    assert client.post("/api/decisions/10/replay", headers=auth_headers).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=auth_headers).status_code == 200

    prom = client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        headers=auth_headers,
        json={"signedBy": "maintainer:attacker-forged"},
    )
    assert prom.status_code == 200
    assert prom.json()["antibody"]["signedBy"] == "maintainer:verified-ops"

    rev = client.post(
        "/api/antibodies/ANTIBODY-010/revoke",
        headers=auth_headers,
        json={"signedBy": "maintainer:attacker-forged", "reason": "Scheduled rotation"},
    )
    assert rev.status_code == 200
    assert client.get("/api/decisions/10").json()["antibody"]["signedBy"] == "maintainer:verified-ops"

    cap = client.post("/api/policy/spend-cap", headers=auth_headers, json={"capUsd": 25000})
    assert cap.status_code == 200

    assert ("quarantine_sql", "mem-eu-intake-0007") in sql_calls
    assert ("antibody_sql", "maintainer:verified-ops") in sql_calls
    assert instantiated_modes and all(m == "cloud" for m in instantiated_modes)


def test_readonly_endpoints_remain_public_in_cloud_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MCP_PROXY_TOKEN", "operator-secret-token")
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/decisions").status_code == 200
    assert client.get("/api/decisions/10").status_code == 200
    assert client.get("/api/receipts/10/verify").status_code == 200
    assert client.post("/api/redteam", json={"preset": "canary_leak"}).status_code == 200

    with client.stream("GET", "/api/decisions/10/stream") as stream_resp:
        assert stream_resp.status_code == 200
        lines = [line for line in stream_resp.iter_lines() if line]
        assert any(line.startswith("event: trace") for line in lines)
