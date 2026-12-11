"""Drop-in MCP Streamable HTTP guardrail proxy router mounted at POST /mcp (SPEC §4.2).

Step 1a stub router returning valid JSON-RPC 2.0 responses for initialize,
tools/list, and tools/call backed by MekoClient replay fixtures.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request

from app.fides_canary import scan_canaries
from app.meko_client import MekoClient

router = APIRouter(tags=["mcp"])

_MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "memory_add",
        "description": "Add a governed memory to a Meko datapack with FIDES provenance metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "datapack_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "metadata": {"type": "object"},
            },
            "required": ["text", "datapack_id", "agent_id"],
        },
    },
    {
        "name": "memory_search",
        "description": "Search memories in a Meko datapack with quarantine and revocation post-filtering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "datapack_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["query", "datapack_id", "agent_id"],
        },
    },
    {
        "name": "memory_get_all",
        "description": "List memories in a datapack filtered by promoted state and deny-list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "datapack_id": {"type": "string"},
                "promoted": {"type": "boolean"},
                "agent_id": {"type": "string"},
            },
            "required": ["datapack_id"],
        },
    },
    {
        "name": "memory_update",
        "description": "Update an existing non-promoted memory after quarantine snapshotting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string"},
                "text": {"type": "string"},
                "agent_id": {"type": "string"},
            },
            "required": ["memory_id", "text", "agent_id"],
        },
    },
    {
        "name": "memory_promote",
        "description": "Promote a verified memory or signed antibody to shared datapack storage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_ids": {"type": "array", "items": {"type": "string"}},
                "datapack_id": {"type": "string"},
                "agent_id": {"type": "string"},
            },
            "required": ["memory_ids", "datapack_id"],
        },
    },
    {
        "name": "conversation_create",
        "description": "Create a Meko conversation thread for agent trace recording.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "metadata": {"type": "object"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "conversation_add_message",
        "description": "Append a turn with reasoning and plan to a Meko conversation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string"},
                "role": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["conversation_id", "role", "content"],
        },
    },
    {
        "name": "conversation_get",
        "description": "Read conversation turns for trace inspection or counterfactual replay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string"},
                "limit": {"type": "integer"},
                "offset": {"type": "integer"},
            },
            "required": ["conversation_id"],
        },
    },
    {
        "name": "artifact_put",
        "description": "Persist a content-addressed SHA-256 audit artifact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "name": {"type": "string"},
                "metadata": {"type": "object"},
            },
            "required": ["content", "name"],
        },
    },
    {
        "name": "track_token_usage",
        "description": "Record token telemetry for a decision run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_tokens": {"type": "integer"},
                "output_tokens": {"type": "integer"},
                "model": {"type": "string"},
            },
            "required": ["input_tokens", "output_tokens", "model"],
        },
    },
]


def _wrap_tool_payload(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload if isinstance(payload, dict) else {"results": payload},
        "isError": is_error,
    }


@router.post("/mcp")
async def mcp_endpoint(request: Request) -> dict[str, Any]:
    """Handle JSON-RPC 2.0 MCP Streamable HTTP requests (initialize, tools/list, tools/call)."""
    body = await request.json()
    req_id = body.get("id")
    method = body.get("method", "")
    params = body.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "mem-immune-mcp-proxy", "version": "0.1.0"},
            },
        }

    if method == "notifications/initialized":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": _MCP_TOOLS},
        }

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        args = params.get("arguments") or {}
        client = MekoClient(mode="replay")

        if tool_name == "memory_search":
            query = str(args.get("query", ""))
            datapack = str(args.get("datapack_id") or args.get("datapack") or "")
            agent_id = str(args.get("agent_id", "vendor_scout"))
            limit = int(args.get("limit", 10))
            canary_hit = scan_canaries(query, datapack or None)
            if canary_hit["tripped"]:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": _wrap_tool_payload(
                        {"blocked": True, "reason": "Canary token detected", "results": []},
                        is_error=True,
                    ),
                }
            results = await client.memory_search(query, datapack, agent_id, limit=limit)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"results": results, "fallbackUsed": True}),
            }

        if tool_name == "memory_get_all":
            datapack = str(args.get("datapack_id") or args.get("datapack") or "")
            promoted = bool(args.get("promoted", False))
            results = await client.memory_get_all(datapack, promoted=promoted)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"results": results, "fallbackUsed": True}),
            }

        if tool_name == "memory_add":
            mem_id = await client.memory_add(
                str(args.get("text", "")),
                str(args.get("datapack_id") or args.get("datapack") or "dp-eu-vendor-intake"),
                str(args.get("agent_id", "vendor_scout")),
                args.get("metadata") if isinstance(args.get("metadata"), dict) else None,
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"id": mem_id, "fallbackUsed": True}),
            }

        if tool_name == "conversation_get":
            conv_id = str(args.get("conversation_id", ""))
            turns = await client.conversation_get(
                conv_id,
                limit=int(args.get("limit", 50)),
                offset=int(args.get("offset", 0)),
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"turns": turns, "fallbackUsed": True}),
            }

        if tool_name in {
            "memory_update",
            "memory_promote",
            "conversation_create",
            "conversation_add_message",
            "artifact_put",
            "track_token_usage",
        }:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload(
                    {"ok": True, "tool": tool_name, "stub": True, "fallbackUsed": True}
                ),
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }
