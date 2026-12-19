"""Unit tests for shared Streamable HTTP MCP transport (`app.mcp_http`)."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.mcp_http import (
    McpHttpTransport,
    extract_mcp_json,
    resolve_local_token,
    schema_accepts_object,
    unwrap_tool_result,
)
from app.meko_client import MekoClient

ROOT = Path(__file__).resolve().parents[2]
PING_MEKO_PATH = ROOT / "backend" / "scripts" / "ping_meko.py"
MCP_HTTP_PATH = ROOT / "backend" / "app" / "mcp_http.py"


def test_extract_mcp_json_parses_sse_and_json() -> None:
    sse_body = "\n".join(
        [
            "event: message",
            'data: {"jsonrpc":"2.0","id":1,"result":{"step":"first"}}',
            "",
            "event: message",
            "data: not-valid-json",
            'data: {"jsonrpc":"2.0","id":1,"result":{"step":"final"}}',
            "data: [DONE]",
        ]
    )
    sse_resp = httpx.Response(
        200,
        headers={"content-type": "text/event-stream; charset=utf-8"},
        text=sse_body,
    )
    assert extract_mcp_json(sse_resp) == {"jsonrpc": "2.0", "id": 1, "result": {"step": "final"}}

    json_resp = httpx.Response(
        200,
        headers={"content-type": "application/json"},
        json={"jsonrpc": "2.0", "id": 2, "result": {"ok": True}},
    )
    assert extract_mcp_json(json_resp) == {"jsonrpc": "2.0", "id": 2, "result": {"ok": True}}

    empty_sse = httpx.Response(200, headers={"content-type": "text/event-stream"}, text="data: [DONE]\n")
    with pytest.raises(ValueError, match="Empty SSE response"):
        extract_mcp_json(empty_sse)


def test_unwrap_tool_result_variants_and_errors() -> None:
    assert unwrap_tool_result({"result": {"structuredContent": {"id": "mem-1"}}}) == {"id": "mem-1"}
    assert unwrap_tool_result({"result": {"structuredContent": {"result": '{"id": "mem-2"}'}}}) == {"id": "mem-2"}
    assert unwrap_tool_result(
        {"result": {"content": [{"type": "text", "text": '{"results": [{"id": "mem-3"}]}'}]}}
    ) == {"results": [{"id": "mem-3"}]}

    with pytest.raises(RuntimeError, match="MCP error: boom"):
        unwrap_tool_result({"error": {"message": "boom"}})

    with pytest.raises(RuntimeError, match="denied"):
        unwrap_tool_result({"result": {"isError": True, "structuredContent": {"detail": "denied"}}})


def test_schema_accepts_object_and_resolve_local_token(monkeypatch: pytest.MonkeyPatch) -> None:
    assert schema_accepts_object({"type": "object"}) is True
    assert schema_accepts_object({"anyOf": [{"type": "string"}, {"type": "object"}]}) is True
    assert schema_accepts_object({"type": "string"}) is False
    assert schema_accepts_object(None) is False

    monkeypatch.delenv("MEKO_LOCAL_TOKEN", raising=False)
    assert resolve_local_token() == ""
    monkeypatch.setenv("MEKO_LOCAL_TOKEN", "  local-secret-token  ")
    assert resolve_local_token() == "local-secret-token"


def test_mcp_http_transport_session_propagation_sse_and_scope_stripping() -> None:
    seen_requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []
    session_token = "sess-mcp-42"

    async def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        method = body["method"]
        seen_requests.append((method, dict(request.headers), body))

        if method == "initialize":
            return httpx.Response(
                200,
                headers={
                    "content-type": "text/event-stream",
                    "Mcp-Session-Id": session_token,
                },
                text='event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-03-26"}}\n\n',
            )
        if method == "notifications/initialized":
            return httpx.Response(202, headers={"Mcp-Session-Id": session_token})
        if method == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "tools": [
                            {
                                "name": "memory_add",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {
                                        "text": {"type": "string"},
                                        "scope": {"type": "string"},
                                        "metadata": {"type": "object"},
                                    },
                                    "required": ["text"],
                                },
                            }
                        ]
                    },
                },
            )
        if method == "tools/call":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='data: {"jsonrpc":"2.0","id":3,"result":{"structuredContent":{"id":"mem-99"}}}\n',
            )
        return httpx.Response(404)

    async def _run() -> Any:
        transport = McpHttpTransport(
            url="https://mcp.example.test/mcp",
            token="tok-abc",
            timeout_s=5.0,
            client_info={"name": "test-client", "version": "1.0.0"},
            force_json_metadata=False,
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as http:
            result = await transport.call_tool(
                http,
                "memory_add",
                {
                    "text": "Keep SOC2 mandatory",
                    "scope": "global",
                    "unused_param": "ignored",
                    "metadata": {"sourceClass": "verified_sql"},
                    "optional_none": None,
                },
            )
            assert transport.session_id == session_token
            assert transport.tool_names == ["memory_add"]
            return result

    res = asyncio.run(_run())
    assert res == {"id": "mem-99"}

    methods = [m for m, _, _ in seen_requests]
    assert methods == ["initialize", "notifications/initialized", "tools/list", "tools/call"]

    # Initialize has no session ID yet; subsequent calls must propagate Mcp-Session-Id.
    assert "mcp-session-id" not in {k.lower() for k in seen_requests[0][1]}
    for _, headers, _ in seen_requests[1:]:
        lowered = {k.lower(): v for k, v in headers.items()}
        assert lowered.get("mcp-session-id") == session_token
        assert lowered.get("authorization") == "Bearer tok-abc"

    # Retired `scope`, unknown keys, and None values must never be forwarded.
    call_args = seen_requests[3][2]["params"]["arguments"]
    assert "scope" not in call_args
    assert "unused_param" not in call_args
    assert "optional_none" not in call_args
    assert call_args["text"] == "Keep SOC2 mandatory"
    # Local mode (force_json_metadata=False) with object-accepting schema preserves dict metadata.
    assert call_args["metadata"] == {"sourceClass": "verified_sql"}


def test_cloud_metadata_json_serialization_parity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Both MekoClient(mode='cloud') and McpHttpTransport(force_json_metadata=True) serialize dict metadata."""
    monkeypatch.setenv("MEKO_API_KEY", "mko-test-cloud-token")

    captured_metadata: list[Any] = []

    def _make_handler() -> Any:
        async def _handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            method = body["method"]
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
                                {
                                    "name": "memory_add",
                                    "inputSchema": {
                                        "type": "object",
                                        "properties": {
                                            "text": {"type": "string"},
                                            "datapack_id": {"type": "string"},
                                            "agent_id": {"type": "string"},
                                            "metadata": {"type": "object"},
                                        },
                                    },
                                }
                            ]
                        },
                    },
                )
            if method == "tools/call":
                captured_metadata.append(body["params"]["arguments"].get("metadata"))
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"id": "mem-cloud-1"}}},
                )
            return httpx.Response(404)

        return _handler

    meta = {"kind": "antibody_ping", "sourceClass": "verified_sql"}

    async def _run() -> None:
        # 1. MekoClient in cloud mode
        meko = MekoClient(mode="cloud", transport=httpx.MockTransport(_make_handler()))
        mem_id = await meko.memory_add("Rule text", "dp-eu-vendor-intake", "vendor_scout", metadata=meta)
        assert mem_id == "mem-cloud-1"

        # 2. McpHttpTransport configured as ping_meko.py does for cloud mode
        ping_transport = McpHttpTransport(
            url="https://mcp.mekodata.ai/mcp",
            token="mko-test-cloud-token",
            force_json_metadata=True,
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(_make_handler())) as http:
            res = await ping_transport.call_tool(
                http,
                "memory_add",
                {"text": "Rule text", "datapack_id": "dp-eu-vendor-intake", "agent_id": "vendor_scout", "metadata": meta},
            )
            assert res == {"id": "mem-cloud-1"}

    asyncio.run(_run())

    assert len(captured_metadata) == 2
    assert all(isinstance(m, str) for m in captured_metadata)
    assert captured_metadata[0] == captured_metadata[1] == json.dumps(meta)


def test_mcp_http_is_lightweight_and_ping_meko_has_no_duplicates() -> None:
    mcp_src = MCP_HTTP_PATH.read_text(encoding="utf-8")
    assert "app.schemas" not in mcp_src
    assert "pydantic" not in mcp_src

    ping_src = PING_MEKO_PATH.read_text(encoding="utf-8")
    for forbidden in (
        "class McpHttpClient",
        "def _extract_mcp_json",
        "def _unwrap_tool_result",
        "def _schema_accepts_object",
        "def _resolve_local_token",
    ):
        assert forbidden not in ping_src

    # Verify ping_meko.py runs directly from repo root without PYTHONPATH
    proc = subprocess.run(
        [sys.executable, str(PING_MEKO_PATH), "--help"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "--mode" in proc.stdout
    assert "--output" in proc.stdout

    # Verify ping_meko module imports cleanly and exposes _call_tool_timed
    spec = importlib.util.spec_from_file_location("ping_meko_test_mod", PING_MEKO_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod, "_call_tool_timed")
