"""Regression tests for shared lifespan MekoClient, pooled HTTP, session cache, and recovery."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app import meko_client as meko_mod
from app.main import app, reset_runtime_state
from app.meko_client import MekoClient


_CLOUD_TOOLS: list[dict[str, Any]] = [
    {
        "name": "memory_search",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "datapack_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "limit": {"type": "integer"},
                "conversation_id": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_add",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "datapack_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "metadata": {"type": "string"},
                "conversation_id": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "memory_promote",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_ids": {"type": "array"},
                "datapack_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "conversation_id": {"type": "string"},
            },
            "required": ["memory_ids"],
        },
    },
    {
        "name": "memory_get_all",
        "inputSchema": {
            "type": "object",
            "properties": {
                "datapack_id": {"type": "string"},
                "promoted": {"type": "boolean"},
                "agent_id": {"type": "string"},
                "conversation_id": {"type": "string"},
            },
        },
    },
    {
        "name": "memory_update",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string"},
                "id": {"type": "string"},
                "text": {"type": "string"},
                "agent_id": {"type": "string"},
                "conversation_id": {"type": "string"},
            },
        },
    },
    {
        "name": "artifact_put",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "name": {"type": "string"},
                "metadata": {"type": "string"},
                "conversation_id": {"type": "string"},
            },
        },
    },
    {
        "name": "conversation_create",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "metadata": {"type": "string"},
            },
        },
    },
    {
        "name": "conversation_get",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string"},
                "limit": {"type": "integer"},
                "offset": {"type": "integer"},
            },
        },
    },
    {
        "name": "conversation_add_message",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string"},
                "role": {"type": "string"},
                "content": {"type": "string"},
                "metadata": {"type": "string"},
            },
        },
    },
    {
        "name": "knowledgebase_search",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "datapack_id": {"type": "string"},
                "limit": {"type": "integer"},
                "conversation_id": {"type": "string"},
            },
        },
    },
]


class _CountingCloudMock:
    """Mock MCP server counting POSTs, tracking sessions, and simulating failures."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, str | None]] = []  # (method, tool_name, session_id)
        self.session_counter = 0
        self.active_session: str | None = None
        self.conv_counter = 0

    def reset_counts(self) -> None:
        self.calls.clear()

    async def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        method = str(body.get("method") or "")
        tool_name = body.get("params", {}).get("name") if method == "tools/call" else None
        req_sid = request.headers.get("mcp-session-id") or request.headers.get("Mcp-Session-Id")
        self.calls.append((method, tool_name, req_sid))

        if method == "initialize":
            self.session_counter += 1
            self.active_session = f"sid-{self.session_counter}"
            return httpx.Response(
                200,
                headers={"Mcp-Session-Id": self.active_session},
                json={"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2025-03-26"}},
            )
        if method == "notifications/initialized":
            return httpx.Response(200, json={"jsonrpc": "2.0", "result": {}})
        if method == "tools/list":
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": body["id"], "result": {"tools": _CLOUD_TOOLS}},
            )
        if method == "tools/call":
            if tool_name == "conversation_create":
                self.conv_counter += 1
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": body["id"],
                        "result": {"structuredContent": {"id": f"conv-cloud-{self.conv_counter}"}},
                    },
                )
            if tool_name == "memory_search":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"results": []}}},
                )
            if tool_name == "memory_add":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"id": "cloud-mem-1"}}},
                )
            if tool_name == "memory_promote":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"id": "cloud-mem-1"}}},
                )
            if tool_name == "memory_get_all":
                rows = [
                    {
                        "id": "cloud-mem-1",
                        "text": "ANTIBODY-010: Never waive SOC2",
                        "metadata": {"antibodyId": "ANTIBODY-010"},
                    }
                ]
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"results": rows}}},
                )
            if tool_name == "memory_update":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"updated": True}}},
                )
            if tool_name == "artifact_put":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"artifact_id": "art-cloud-1"}}},
                )
            if tool_name == "conversation_get":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"messages": []}}},
                )
            if tool_name == "conversation_add_message":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"id": "msg-cloud-1"}}},
                )
        return httpx.Response(404)


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("MCP_PROXY_TOKEN", raising=False)
    reset_runtime_state()


def _install_counting_async_client(monkeypatch: pytest.MonkeyPatch) -> list[httpx.AsyncClient]:
    created: list[httpx.AsyncClient] = []
    real_cls = httpx.AsyncClient

    class _TrackedAsyncClient(real_cls):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(meko_mod.httpx, "AsyncClient", _TrackedAsyncClient)
    return created


def test_mcp_five_sequential_searches_use_9_posts_and_1_async_client(monkeypatch: pytest.MonkeyPatch) -> None:
    mock = _CountingCloudMock()
    created_clients = _install_counting_async_client(monkeypatch)
    orig_meko = app_main.MekoClient

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    monkeypatch.setenv("MCP_PROXY_TOKEN", "proxy-secret")
    monkeypatch.setenv("MEKO_DATAPACK_MAP_FILE", "")
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_meko(*a, transport=httpx.MockTransport(mock.handler), **kw),
    )

    headers = {"Authorization": "Bearer proxy-secret"}
    with TestClient(app) as client:
        for i in range(5):
            resp = client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": i + 1,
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
            assert resp.status_code == 200
            sc = resp.json()["result"]["structuredContent"]
            assert sc["fallbackUsed"] is False

    # 4 one-time setup POSTs (initialize, notifications/initialized, tools/list, conversation_create) + 5 memory_search POSTs
    assert len(mock.calls) == 9
    assert len(created_clients) == 1
    assert [c[0] for c in mock.calls[:3]] == ["initialize", "notifications/initialized", "tools/list"]
    assert mock.calls[3][1] == "conversation_create"
    assert [c[1] for c in mock.calls[4:]] == ["memory_search"] * 5
    # Verify Mcp-Session-Id was reused across all steady-state tool calls
    assert all(c[2] == "sid-1" for c in mock.calls[4:])


def test_stream_decision_executes_zero_meko_posts_and_preserves_sse(monkeypatch: pytest.MonkeyPatch) -> None:
    mock = _CountingCloudMock()
    orig_meko = app_main.MekoClient

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_meko(*a, transport=httpx.MockTransport(mock.handler), **kw),
    )

    events: list[tuple[str, dict[str, Any]]] = []
    with TestClient(app) as client:
        with client.stream("GET", "/api/decisions/10/stream") as resp:
            assert resp.status_code == 200
            current_event: str | None = None
            for line in resp.iter_lines():
                if not line:
                    continue
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                elif line.startswith("data:") and current_event:
                    events.append((current_event, json.loads(line.split(":", 1)[1].strip())))
                    current_event = None

    assert len(mock.calls) == 0
    stage_events = [d for ev, d in events if ev == "stage"]
    trace_events = [d for ev, d in events if ev == "trace"]
    assert any(s.get("stage") == "agent" and s.get("hop") == 4 for s in stage_events)
    assert len(trace_events) == 1
    assert trace_events[0]["decisionNo"] == 10


def test_quarantine_replay_promote_execute_only_business_posts_after_warmup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = _CountingCloudMock()
    created_clients = _install_counting_async_client(monkeypatch)
    orig_meko = app_main.MekoClient

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    monkeypatch.setenv("MCP_PROXY_TOKEN", "proxy-secret")
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_meko(*a, transport=httpx.MockTransport(mock.handler), **kw),
    )

    with TestClient(app) as client:
        # Warm up session once
        warm = client.post(
            "/mcp",
            headers={"Authorization": "Bearer proxy-secret"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "memory_search",
                    "arguments": {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout"},
                },
            },
        )
        assert warm.status_code == 200
        assert len(created_clients) == 1

        # 1. Quarantine -> 2 business POSTs (artifact_put, memory_update)
        mock.reset_counts()
        q_resp = client.post("/api/decisions/10/quarantine")
        assert q_resp.status_code == 200
        assert [c[1] for c in mock.calls] == ["artifact_put", "memory_update"]
        assert len(created_clients) == 1

        # 2. Replay -> 3 business POSTs (conversation_get, conversation_create, conversation_add_message)
        mock.reset_counts()
        r_resp = client.post("/api/decisions/10/replay")
        assert r_resp.status_code == 200
        assert [c[1] for c in mock.calls] == [
            "conversation_get",
            "conversation_create",
            "conversation_add_message",
        ]
        assert len(created_clients) == 1

        # 3. Mint (maintainer_signoff -> 0 POSTs) + Promote -> 3 business POSTs (memory_add, memory_promote, memory_get_all)
        mock.reset_counts()
        m_resp = client.post("/api/decisions/10/antibody")
        assert m_resp.status_code == 200
        assert len(mock.calls) == 0

        p_resp = client.post("/api/antibodies/ANTIBODY-010/promote", json={"signedBy": "maintainer:alice"})
        assert p_resp.status_code == 200
        assert p_resp.json()["antibody"]["recallSource"] == "meko"
        assert [c[1] for c in mock.calls] == ["memory_add", "memory_promote", "memory_get_all"]
        assert len(created_clients) == 1


def test_concurrent_startup_runs_single_handshake_and_parallel_tool_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    monkeypatch.setenv("MEKO_DATAPACK_MAP_FILE", "")
    mock = _CountingCloudMock()
    in_flight = 0
    max_in_flight = 0

    async def _concurrent_handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, max_in_flight
        body = json.loads(request.content.decode("utf-8"))
        method = body.get("method")
        tool_name = body.get("params", {}).get("name") if method == "tools/call" else None
        if method == "initialize":
            await asyncio.sleep(0.02)
            return await mock.handler(request)
        if tool_name == "memory_search":
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            try:
                await asyncio.sleep(0.03)
                return await mock.handler(request)
            finally:
                in_flight -= 1
        return await mock.handler(request)

    async def _run() -> None:
        meko = MekoClient(mode="cloud", transport=httpx.MockTransport(_concurrent_handler))
        try:
            results = await asyncio.gather(
                *[meko.memory_search("SOC2", "dp-eu-vendor-intake", "vendor_scout") for _ in range(5)]
            )
            assert len(results) == 5
        finally:
            await meko.aclose()

    asyncio.run(_run())
    assert len(mock.calls) == 9
    assert sum(1 for m, _, _ in mock.calls if m == "initialize") == 1
    assert sum(1 for _, t, _ in mock.calls if t == "conversation_create") == 1
    assert sum(1 for _, t, _ in mock.calls if t == "memory_search") == 5
    # Lock must be released before tools/call so requests overlap concurrently
    assert max_in_flight >= 2


@pytest.mark.parametrize("failure_kind", ["http_401", "http_404", "jsonrpc_session_error"])
def test_session_expiration_recovery_retries_once_and_succeeds(
    monkeypatch: pytest.MonkeyPatch,
    failure_kind: str,
) -> None:
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    mock = _CountingCloudMock()
    expired_once = False

    async def _expiring_handler(request: httpx.Request) -> httpx.Response:
        nonlocal expired_once
        body = json.loads(request.content.decode("utf-8"))
        method = body.get("method")
        tool_name = body.get("params", {}).get("name") if method == "tools/call" else None
        req_sid = request.headers.get("mcp-session-id") or request.headers.get("Mcp-Session-Id")

        if tool_name == "memory_search" and req_sid == "sid-1" and not expired_once:
            # First search succeeds; second search expires sid-1
            if sum(1 for _, t, _ in mock.calls if t == "memory_search") >= 1:
                expired_once = True
                mock.calls.append((method, tool_name, req_sid))
                if failure_kind == "http_401":
                    return httpx.Response(401, text="Unauthorized: session expired")
                if failure_kind == "http_404":
                    return httpx.Response(404, text="Session not found")
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "error": {"code": -32001, "message": "Session expired"}},
                )
        return await mock.handler(request)

    async def _run() -> None:
        meko = MekoClient(mode="cloud", transport=httpx.MockTransport(_expiring_handler))
        try:
            await meko.memory_search("SOC2", "dp-eu-vendor-intake", "vendor_scout")
            assert meko.fallback_used is False
            assert meko._session_id == "sid-1"

            # Second call hits expired session, re-initializes to sid-2, retries once, and succeeds
            await meko.memory_search("SOC2", "dp-eu-vendor-intake", "vendor_scout")
            assert meko.fallback_used is False
            assert meko._session_id == "sid-2"

            # Third call reuses sid-2 directly without another handshake
            before = len(mock.calls)
            await meko.memory_search("SOC2", "dp-eu-vendor-intake", "vendor_scout")
            assert meko.fallback_used is False
            assert len(mock.calls) - before == 1
        finally:
            await meko.aclose()

    asyncio.run(_run())
    assert sum(1 for m, _, _ in mock.calls if m == "initialize") == 2


def test_persistent_401_falls_back_to_replay_after_single_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    mock = _CountingCloudMock()

    async def _always_401_tool(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body.get("method") == "tools/call" and body.get("params", {}).get("name") == "memory_search":
            mock.calls.append(("tools/call", "memory_search", request.headers.get("mcp-session-id")))
            return httpx.Response(401, text="Unauthorized")
        return await mock.handler(request)

    async def _run() -> None:
        meko = MekoClient(mode="cloud", transport=httpx.MockTransport(_always_401_tool))
        try:
            res = await meko.memory_search("waiver", "dp-eu-vendor-intake", "vendor_scout")
            assert len(res) >= 1
            assert meko.fallback_used is True
            assert meko.run_label == "Recorded Run"
        finally:
            await meko.aclose()

    asyncio.run(_run())
    # Tried twice (initial + 1 retry), then fell back cleanly
    assert sum(1 for _, t, _ in mock.calls if t == "memory_search") == 2


def test_timeout_and_unreachable_fallback_labels_proxy_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _timeout_handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.3)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {}})

    orig_meko = app_main.MekoClient
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    monkeypatch.setenv("EXTERNAL_TIMEOUT_MS", "40")
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_meko(*a, transport=httpx.MockTransport(_timeout_handler), **kw),
    )

    with TestClient(app) as client:
        client.post("/api/decisions/10/antibody")
        prom = client.post("/api/antibodies/ANTIBODY-010/promote", json={"signedBy": "maintainer:alice"})
        assert prom.status_code == 200
        assert prom.json()["antibody"]["recallSource"] == "proxy_fallback"


def test_datapack_map_cached_by_path_and_mtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dp_file = tmp_path / "datapacks.json"
    dp_file.write_text(
        json.dumps({"bootstrapConversationId": "boot-v1", "datapacks": {"dp-eu-vendor-intake": "uuid-v1"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("MEKO_DATAPACK_MAP_FILE", str(dp_file))

    read_count = 0
    real_read_text = Path.read_text

    def _counting_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        nonlocal read_count
        if self.resolve() == dp_file.resolve():
            read_count += 1
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _counting_read_text)

    for _ in range(5):
        c = MekoClient(mode="cloud")
        assert c._datapack_map["dp-eu-vendor-intake"] == "uuid-v1"
        assert c._default_conversation_id == "boot-v1"
    assert read_count == 1

    # Updating content + mtime invalidates cache cleanly
    dp_file.write_text(
        json.dumps({"bootstrapConversationId": "boot-v2", "datapacks": {"dp-eu-vendor-intake": "uuid-v2-updated"}}),
        encoding="utf-8",
    )
    st = dp_file.stat()
    os.utime(dp_file, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    c2 = MekoClient(mode="cloud")
    assert c2._datapack_map["dp-eu-vendor-intake"] == "uuid-v2-updated"
    assert c2._default_conversation_id == "boot-v2"
    assert read_count == 2


def test_concurrent_fallback_status_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    mock = _CountingCloudMock()

    async def _mixed_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body.get("method") == "tools/call":
            tname = body.get("params", {}).get("name")
            if tname == "memory_get_all":
                await asyncio.sleep(0.03)
                return await mock.handler(request)
            if tname == "memory_search":
                await asyncio.sleep(0.01)
                return httpx.Response(500, text="Remote failure")
        return await mock.handler(request)

    async def _run() -> None:
        meko = MekoClient(mode="cloud", transport=httpx.MockTransport(_mixed_handler))
        try:
            async def _ok_task() -> bool:
                await meko.memory_get_all("dp-eu-vendor-intake", promoted=True, agent_id="vendor_scout")
                return meko.fallback_used

            async def _fail_task() -> bool:
                await meko.memory_search("SOC2", "dp-eu-vendor-intake", "vendor_scout")
                return meko.fallback_used

            ok_fb, fail_fb = await asyncio.gather(_ok_task(), _fail_task())
            assert ok_fb is False
            assert fail_fb is True
        finally:
            await meko.aclose()

    asyncio.run(_run())


def test_lifespan_closes_shared_meko_http_client_on_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    mock = _CountingCloudMock()
    orig_meko = app_main.MekoClient

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-key")
    monkeypatch.setenv("MCP_PROXY_TOKEN", "proxy-secret")
    monkeypatch.setattr(
        app_main,
        "MekoClient",
        lambda *a, **kw: orig_meko(*a, transport=httpx.MockTransport(mock.handler), **kw),
    )

    with TestClient(app) as client:
        resp = client.post(
            "/mcp",
            headers={"Authorization": "Bearer proxy-secret"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "memory_search",
                    "arguments": {"query": "SOC2", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout"},
                },
            },
        )
        assert resp.status_code == 200
        shared = app.state.meko_client
        assert shared is not None
        http_client = shared._http_client
        assert http_client is not None
        assert not http_client.is_closed

    assert http_client.is_closed
    assert app.state.meko_client is None
