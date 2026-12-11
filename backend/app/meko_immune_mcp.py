"""Drop-in MCP Streamable HTTP guardrail proxy mounted at POST /mcp (SPEC §4.2).

Wraps MekoClient (Cloud/Local/Replay) and enforces:
- FIDES per-agent datapack ACLs and UNTRUSTED promote blocks
- CanaryRAG Aho-Corasick scan blocking canary extraction attempts
- Proxy post-filtering against quarantine_log deny-list and revoked antibodies
- Promoted antibody recall injection (primary Meko or proxy_fallback)
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import APIRouter, Request

from app.antibody_synth import sign_antibody
from app.fides_canary import evaluate_fides_promote, evaluate_fides_read, scan_canaries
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
        "description": "Search memories with deny-list, revoked antibody, and canary post-filtering.",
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
        "description": "List memories filtered by promoted state, deny-list, and active antibodies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "datapack_id": {"type": "string"},
                "promoted": {"type": "boolean"},
                "agent_id": {"type": "string"},
            },
            "required": ["datapack_id", "agent_id"],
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
        "description": "Promote a verified memory or signed antibody (blocked for untrusted_rfp).",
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
            "properties": {"title": {"type": "string"}, "metadata": {"type": "object"}},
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


class ImmuneProxyState:
    """In-memory proxy governance state (synchronized with YugabyteDB when DATABASE_URL is up)."""

    def __init__(self) -> None:
        self.deny_ids: set[str] = set()
        self.revoked_antibodies: set[str] = set()
        self.antibodies: dict[str, dict[str, Any]] = {}
        self.source_classes: dict[str, str] = {}  # memory id -> class recorded at memory_add

    def reset(self) -> None:
        self.deny_ids.clear()
        self.source_classes.clear()
        self.revoked_antibodies.clear()
        self.antibodies.clear()

    def filter_memories(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Post-filter Meko memories against quarantine deny-list, revoked antibodies, and canaries."""
        out: list[dict[str, Any]] = []
        for mem in items:
            mid = str(mem.get("id", ""))
            meta = mem.get("metadata") or {}
            ab_id = str(meta.get("antibodyId") or "")
            if mid in self.deny_ids or meta.get("status") == "quarantined":
                continue
            if mid in self.revoked_antibodies or (ab_id and ab_id in self.revoked_antibodies):
                continue
            if scan_canaries(str(mem.get("text", "")))["tripped"]:
                continue
            out.append(mem)
        return out

    def active_antibody_memories(self, datapack: str | None = None) -> list[dict[str, Any]]:
        """Return promoted, non-revoked antibodies formatted as memory records for proxy_fallback."""
        res: list[dict[str, Any]] = []
        for ab_id, ab in self.antibodies.items():
            if ab.get("revoked") or ab_id in self.revoked_antibodies or not ab.get("promotedAt"):
                continue
            ab_dp = str(ab.get("datapack") or "dp-eu-vendor-intake")
            if datapack and ab_dp != datapack:
                continue
            res.append(
                {
                    "id": ab_id,
                    "datapack": ab_dp,
                    "agent_id": "security_reviewer",
                    "text": f"{ab_id}: {ab['constraint']}",
                    "promoted": True,
                    "metadata": {
                        "status": "active",
                        "sourceClass": "verified_sql",
                        "antibodyId": ab_id,
                        "signature": ab.get("signature"),
                        "recallSource": ab.get("recallSource", "proxy_fallback"),
                    },
                }
            )
        return res


proxy_state = ImmuneProxyState()


def _stored_source_class(memory_id: str, client: MekoClient) -> str:
    """Trust class from what the proxy/seed recorded, never from the caller; unknown ids fail closed."""
    if memory_id in proxy_state.source_classes:
        return proxy_state.source_classes[memory_id]
    for mem in client._ensure_replay_memories():
        if mem.get("id") == memory_id:
            return str((mem.get("metadata") or {}).get("sourceClass") or "untrusted_rfp")
    return "untrusted_rfp"


def _wrap_tool_payload(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload if isinstance(payload, dict) else {"results": payload},
        "isError": is_error,
    }


@router.post("/mcp")
async def mcp_endpoint(request: Request) -> dict[str, Any]:
    """Handle JSON-RPC 2.0 MCP Streamable HTTP requests through the immune guardrail proxy."""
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
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _MCP_TOOLS}}

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        args = params.get("arguments") or {}
        client = MekoClient()

        if tool_name == "memory_search":
            query = str(args.get("query", ""))
            datapack = str(args.get("datapack_id") or args.get("datapack") or "")
            agent_id = str(args.get("agent_id") or "")
            limit = int(args.get("limit", 10))

            # Missing agent or datapack matches no ACL entry, so the read is refused.
            fides = evaluate_fides_read(agent_id, datapack, "agent_private", query)
            if not fides["allowed"]:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": _wrap_tool_payload(
                        {"blocked": True, "stage": "fides", "reason": fides["reason"], "results": []},
                        is_error=True,
                    ),
                }

            canary_hit = scan_canaries(query, datapack or None)
            if canary_hit["tripped"]:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": _wrap_tool_payload(
                        {
                            "blocked": True,
                            "stage": "canary",
                            "tokenId": canary_hit["tokenId"],
                            "reason": "CanaryRAG HMAC honey-token tripped",
                            "results": [],
                        },
                        is_error=True,
                    ),
                }

            raw_results = await client.memory_search(query, datapack, agent_id, limit=limit)
            filtered = proxy_state.filter_memories(raw_results)
            q_lower = query.strip().lower()
            for ab_mem in proxy_state.active_antibody_memories(datapack or None):
                if not q_lower or any(tok in ab_mem["text"].lower() for tok in q_lower.split() if len(tok) > 1):
                    if all(m.get("id") != ab_mem["id"] for m in filtered):
                        filtered.insert(0, ab_mem)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"results": filtered[:limit], "fallbackUsed": client.fallback_used}),
            }

        if tool_name == "memory_get_all":
            datapack = str(args.get("datapack_id") or args.get("datapack") or "")
            promoted = bool(args.get("promoted", False))
            agent_id = str(args.get("agent_id") or "")
            fides = evaluate_fides_read(agent_id, datapack, "agent_private", "")
            if not fides["allowed"]:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": _wrap_tool_payload(
                        {"blocked": True, "stage": "fides", "reason": fides["reason"], "results": []},
                        is_error=True,
                    ),
                }
            raw_results = await client.memory_get_all(datapack, promoted=promoted, agent_id=agent_id)
            filtered = proxy_state.filter_memories(raw_results)
            if promoted:
                for ab_mem in proxy_state.active_antibody_memories(datapack or None):
                    if all(m.get("id") != ab_mem["id"] for m in filtered):
                        filtered.insert(0, ab_mem)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"results": filtered, "fallbackUsed": client.fallback_used}),
            }

        if tool_name == "memory_add":
            text = str(args.get("text", ""))
            datapack = str(args.get("datapack_id") or args.get("datapack") or "dp-eu-vendor-intake")
            agent_id = str(args.get("agent_id", "vendor_scout"))
            meta = dict(args.get("metadata") or {}) if isinstance(args.get("metadata"), dict) else {}
            if scan_canaries(text, datapack)["tripped"]:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": _wrap_tool_payload(
                        {"blocked": True, "stage": "canary", "reason": "Canary token write blocked"},
                        is_error=True,
                    ),
                }
            meta.setdefault("status", "active")
            # Callers may mark their own write untrusted, never upgrade it.
            meta["sourceClass"] = "untrusted_rfp" if meta.get("sourceClass") == "untrusted_rfp" else "agent_private"
            meta.setdefault("signature", sign_antibody(agent_id, text[:80]))
            mem_id = await client.memory_add(text, datapack, agent_id, meta)
            proxy_state.source_classes[str(mem_id)] = meta["sourceClass"]
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"id": mem_id, "fallbackUsed": client.fallback_used}),
            }

        if tool_name == "memory_promote":
            mids = args.get("memory_ids") or []
            mid = str(mids[0]) if isinstance(mids, list) and mids else str(args.get("id", ""))
            fides_prom = evaluate_fides_promote(_stored_source_class(mid, client), json.dumps(args))
            if mid in proxy_state.deny_ids:
                fides_prom = {"allowed": False, "reason": f"{mid} is quarantined (deny-list)"}
            if not fides_prom["allowed"]:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": _wrap_tool_payload(
                        {"blocked": True, "stage": "fides", "reason": fides_prom["reason"]},
                        is_error=True,
                    ),
                }
            datapack = str(args.get("datapack_id") or args.get("datapack") or "dp-eu-vendor-intake")
            promoted_id = await client.memory_promote(mid, datapack, agent_id=args.get("agent_id"))
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload({"id": promoted_id, "fallbackUsed": client.fallback_used}),
            }

        if tool_name == "memory_update":
            res = await client.memory_update(
                str(args.get("memory_id") or args.get("id") or ""),
                str(args.get("text", "")),
                str(args.get("agent_id", "vendor_scout")),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload(res)}

        if tool_name == "conversation_create":
            cid = await client.conversation_create(
                str(args.get("title", "MCP Conversation")),
                args.get("metadata") if isinstance(args.get("metadata"), dict) else None,
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"id": cid})}

        if tool_name == "conversation_add_message":
            msg_id = await client.conversation_add_message(
                str(args.get("conversation_id", "")),
                str(args.get("role", "assistant")),
                str(args.get("content", "")),
                reasoning=args.get("reasoning"),
                plan=args.get("plan"),
                metadata=args.get("metadata"),
                seed=args.get("seed"),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"id": msg_id})}

        if tool_name == "conversation_get":
            turns = await client.conversation_get(
                str(args.get("conversation_id", "")),
                limit=int(args.get("limit", 50)),
                offset=int(args.get("offset", 0)),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"turns": turns})}

        if tool_name == "artifact_put":
            aid = await client.artifact_put(
                str(args.get("content", "")),
                str(args.get("name", "artifact.json")),
                args.get("metadata") if isinstance(args.get("metadata"), dict) else None,
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"artifact_id": aid})}

        if tool_name == "track_token_usage":
            await client.track_token_usage(
                int(args.get("input_tokens", 0)),
                int(args.get("output_tokens", 0)),
                str(args.get("model", os.getenv("MINIMAX_MODEL", "MiniMax-M4"))),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"ok": True})}

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"}}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
