"""Shared async Streamable HTTP MCP transport helpers and client.

Lightweight module with zero Pydantic schema or replay-seed dependencies so
both the FastAPI backend (`app.meko_client`) and CLI diagnostic scripts
(`backend/scripts/ping_meko.py`) share one authoritative MCP protocol layer.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

DEFAULT_PROTOCOL_VERSION = "2025-03-26"
DEFAULT_CLIENT_INFO: dict[str, str] = {"name": "mem-immune-mcp", "version": "0.1.0"}


def extract_mcp_json(resp: httpx.Response) -> dict[str, Any]:
    """Parse JSON-RPC payload from application/json or text/event-stream response."""
    ctype = (resp.headers.get("content-type") or "").lower()
    raw_text = resp.text
    if "text/event-stream" in ctype:
        last_obj: dict[str, Any] | None = None
        for line in raw_text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("data:"):
                continue
            payload_str = stripped[5:].strip()
            if not payload_str or payload_str == "[DONE]":
                continue
            try:
                parsed = json.loads(payload_str)
                if isinstance(parsed, dict):
                    last_obj = parsed
            except json.JSONDecodeError:
                continue
        if last_obj is None:
            raise ValueError(f"Empty SSE response (status {resp.status_code})")
        return last_obj
    parsed = resp.json()
    if not isinstance(parsed, dict):
        raise ValueError(f"Unexpected JSON-RPC response type: {type(parsed).__name__}")
    return parsed


def unwrap_tool_result(rpc_payload: dict[str, Any]) -> Any:
    """Extract tool payload from a JSON-RPC tools/call response or raise RuntimeError."""
    if rpc_payload.get("error"):
        err = rpc_payload["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise RuntimeError(f"MCP error: {msg}")

    result = rpc_payload.get("result")
    if not isinstance(result, dict):
        raise RuntimeError("Missing MCP result object")

    is_error = bool(result.get("isError"))
    sc = result.get("structuredContent")
    if sc is not None:
        if isinstance(sc, dict) and set(sc.keys()) == {"result"} and isinstance(sc["result"], str):
            try:
                sc = json.loads(sc["result"])
            except json.JSONDecodeError:
                pass
        if is_error:
            err_msg = (
                sc.get("detail") or sc.get("error") or json.dumps(sc)
                if isinstance(sc, dict)
                else str(sc)
            )
            raise RuntimeError(str(err_msg))
        if isinstance(sc, dict) and sc.get("error") and "results" not in sc:
            raise RuntimeError(str(sc.get("detail") or sc.get("error")))
        return sc

    content = result.get("content")
    if isinstance(content, list):
        texts = [
            item["text"]
            for item in content
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str)
        ]
        joined = "\n".join(texts).strip()
        if joined:
            try:
                parsed = json.loads(joined)
            except json.JSONDecodeError:
                parsed = joined
            if is_error:
                err_msg = (
                    parsed.get("detail") or parsed.get("error") or parsed.get("message") or joined
                    if isinstance(parsed, dict)
                    else joined
                )
                raise RuntimeError(str(err_msg))
            if isinstance(parsed, dict) and parsed.get("error") and "results" not in parsed:
                raise RuntimeError(str(parsed.get("detail") or parsed.get("error")))
            return parsed

    if is_error:
        raise RuntimeError("MCP tool returned isError=true")
    return result


def schema_accepts_object(prop_schema: Any) -> bool:
    """Return True when a JSON schema property accepts an object value."""
    if not isinstance(prop_schema, dict):
        return False
    if prop_schema.get("type") == "object":
        return True
    return any(
        isinstance(variant, dict) and variant.get("type") == "object"
        for variant in prop_schema.get("anyOf", [])
    )


def resolve_local_token() -> str:
    """Resolve optional local Meko bearer token from the environment."""
    return os.getenv("MEKO_LOCAL_TOKEN", "").strip()


class McpHttpTransport:
    """Reusable async Streamable HTTP MCP transport (JSON-RPC 2.0, never sends `scope`)."""

    def __init__(
        self,
        url: str,
        token: str | None = None,
        *,
        timeout_s: float = 10.0,
        client_info: dict[str, str] | None = None,
        force_json_metadata: bool = False,
        protocol_version: str = DEFAULT_PROTOCOL_VERSION,
    ) -> None:
        self.url = url
        self.token = (token or "").strip() or None
        self.timeout_s = timeout_s
        self.client_info = dict(client_info) if client_info is not None else dict(DEFAULT_CLIENT_INFO)
        self.force_json_metadata = force_json_metadata
        self.protocol_version = protocol_version

        self.session_id: str | None = None
        self._req_id = 0
        self.initialized = False
        self.tool_schemas: dict[str, dict[str, Any]] = {}
        self.tool_required: dict[str, set[str]] = {}
        self.tool_names: list[str] = []

    def headers(self) -> dict[str, str]:
        """Build Streamable HTTP MCP request headers."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        return headers

    async def rpc(
        self,
        client: httpx.AsyncClient,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        notify: bool = False,
    ) -> dict[str, Any]:
        """Send a JSON-RPC 2.0 request or notification over Streamable HTTP."""
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not notify:
            self._req_id += 1
            body["id"] = self._req_id
        if params is not None:
            body["params"] = params

        resp = await client.post(
            self.url,
            headers=self.headers(),
            json=body,
            timeout=self.timeout_s,
        )
        sid = resp.headers.get("mcp-session-id") or resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        if notify:
            return {"status": resp.status_code}
        if resp.status_code >= 400:
            detail = resp.text[:240]
            msg = f"HTTP {resp.status_code} on {method}: {detail}" if detail else f"HTTP {resp.status_code} on {method}"
            raise RuntimeError(msg)
        return extract_mcp_json(resp)

    async def ensure_initialized(self, client: httpx.AsyncClient) -> list[str]:
        """Perform MCP initialize handshake and cache tools/list schemas once."""
        if self.initialized:
            return list(self.tool_names)

        await self.rpc(
            client,
            "initialize",
            {
                "protocolVersion": self.protocol_version,
                "capabilities": {},
                "clientInfo": self.client_info,
            },
        )
        await self.rpc(client, "notifications/initialized", notify=True)
        tools_rpc = await self.rpc(client, "tools/list", {})
        tools = (tools_rpc.get("result") or {}).get("tools") or []
        names: list[str] = []
        for tool in tools:
            if not isinstance(tool, dict) or "name" not in tool:
                continue
            name = str(tool["name"])
            names.append(name)
            schema = tool.get("inputSchema") or {}
            props = schema.get("properties") if isinstance(schema, dict) else {}
            req = schema.get("required") if isinstance(schema, dict) else []
            if isinstance(props, dict):
                self.tool_schemas[name] = props
            if isinstance(req, list):
                self.tool_required[name] = {str(r) for r in req}
        self.tool_names = names
        self.initialized = True
        return list(names)

    def prepare_arguments(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Strip retired `scope`/None values, filter by cached schema, and serialize metadata."""
        # Never forward `scope` (retired in Meko v2.1.0+).
        clean_args = {k: v for k, v in arguments.items() if k != "scope" and v is not None}
        props = self.tool_schemas.get(tool_name) or {}
        filtered = {k: v for k, v in clean_args.items() if k in props} if props else dict(clean_args)
        if "metadata" in filtered and isinstance(filtered["metadata"], dict):
            if self.force_json_metadata or not schema_accepts_object(props.get("metadata")):
                filtered["metadata"] = json.dumps(filtered["metadata"])
        return filtered

    async def call_tool(
        self,
        client: httpx.AsyncClient,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        ensure_init: bool = True,
    ) -> Any:
        """Invoke an MCP tool via tools/call and return the unwrapped result."""
        if ensure_init:
            await self.ensure_initialized(client)
        filtered = self.prepare_arguments(tool_name, arguments)
        rpc_payload = await self.rpc(
            client,
            "tools/call",
            {"name": tool_name, "arguments": filtered},
        )
        return unwrap_tool_result(rpc_payload)
