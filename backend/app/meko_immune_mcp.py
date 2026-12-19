"""Drop-in MCP Streamable HTTP guardrail proxy mounted at POST /mcp (SPEC §4.2).

Wraps MekoClient (Cloud/Local/Replay) and enforces:
- FIDES per-agent datapack ACLs and UNTRUSTED promote blocks
- CanaryRAG Aho-Corasick scan blocking canary extraction attempts
- Proxy post-filtering against quarantine_log deny-list and revoked antibodies
- Promoted antibody recall injection (primary Meko or proxy_fallback)
"""

from __future__ import annotations

import hmac
import json
import os
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.antibody_synth import sign_antibody
from app.fides_canary import evaluate_fides_promote, evaluate_fides_read, evaluate_fides_write, scan_canaries
from app.meko_client import MekoClient
from app.session_store import ImmuneProxyState, session_manager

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
            "required": ["memory_ids", "datapack_id", "agent_id"],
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


proxy_state = session_manager.default.proxy_state


def _stored_source_class(memory_id: str, client: MekoClient, state: ImmuneProxyState) -> str:
    """Trust class from what the proxy/seed recorded, never from the caller; unknown ids fail closed."""
    if memory_id in state.source_classes:
        return state.source_classes[memory_id]
    for mem in client._ensure_replay_memories():
        if mem.get("id") == memory_id:
            return str((mem.get("metadata") or {}).get("sourceClass") or "untrusted_rfp")
    return "untrusted_rfp"


def _stored_datapack(memory_id: str, client: MekoClient, state: ImmuneProxyState) -> str | None:
    """Authoritative datapack from proxy state or seeded memories; unknown ids return None (fail closed)."""
    if memory_id in state.memory_datapacks:
        return state.memory_datapacks[memory_id]
    for mem in client._ensure_replay_memories():
        if mem.get("id") == memory_id:
            dp = mem.get("datapack")
            return str(dp) if dp else None
    return None


def _wrap_tool_payload(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload if isinstance(payload, dict) else {"results": payload},
        "isError": is_error,
    }


_MAX_TEXT_BYTES = 8192


def _rpc_invalid_params(req_id: Any, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": message}}


def _check_mcp_auth(request: Request) -> JSONResponse | None:
    raw_mode = os.getenv("MEKO_MODE", "local").strip().lower()
    mode = raw_mode if raw_mode in {"cloud", "local", "replay"} else "replay"
    if mode == "replay":
        return None
    expected = os.getenv("MCP_PROXY_TOKEN", "").strip()
    auth = request.headers.get("Authorization", "")
    token = auth[7:].strip() if auth.startswith("Bearer ") else ""
    if not expected or not token or not hmac.compare_digest(token, expected):
        return JSONResponse(
            status_code=401,
            content={"detail": "Unauthorized: invalid or missing MCP proxy bearer token"},
        )
    return None


def _strict_int(val: Any, default: int, *, field_name: str, min_val: int = 0) -> int:
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int) or val < min_val:
        raise ValueError(f"Invalid integer for '{field_name}'")
    return val


def _strict_bool(val: Any, default: bool, *, field_name: str) -> bool:
    if val is None:
        return default
    if not isinstance(val, bool):
        raise ValueError(f"Invalid boolean for '{field_name}'")
    return val


def _strict_str(val: Any, default: str = "", *, field_name: str, max_bytes: int | None = None) -> str:
    if val is None:
        return default
    if not isinstance(val, str):
        raise ValueError(f"Invalid string for '{field_name}'")
    if max_bytes is not None and len(val.encode("utf-8")) > max_bytes:
        raise ValueError(f"'{field_name}' exceeds {max_bytes}-byte limit")
    return val


def _optional_dict(val: Any, *, field_name: str) -> dict[str, Any] | None:
    if val is None:
        return None
    if not isinstance(val, dict):
        raise ValueError(f"Invalid object for '{field_name}'")
    return val


def _optional_str_list(val: Any, *, field_name: str) -> list[str] | None:
    if val is None:
        return None
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise ValueError(f"Invalid string array for '{field_name}'")
    return val


@router.post("/mcp")
async def mcp_endpoint(request: Request) -> Any:
    """Handle JSON-RPC 2.0 MCP Streamable HTTP requests through the immune guardrail proxy."""
    auth_err = _check_mcp_auth(request)
    if auth_err is not None:
        return auth_err

    try:
        body = await request.json()
    except Exception:
        return _rpc_invalid_params(None, "Invalid JSON payload")
    if not isinstance(body, dict):
        return _rpc_invalid_params(None, "Request body must be a JSON object")

    req_id = body.get("id")
    method = body.get("method", "")
    if not isinstance(method, str):
        return _rpc_invalid_params(req_id, "Invalid 'method' type")
    params_raw = body.get("params")
    if params_raw is None:
        params: dict[str, Any] = {}
    elif isinstance(params_raw, dict):
        params = params_raw
    else:
        return _rpc_invalid_params(req_id, "Invalid 'params' object")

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
        tool_name = params.get("name", "")
        if not isinstance(tool_name, str) or not tool_name:
            return _rpc_invalid_params(req_id, "Invalid tool 'name'")
        args_raw = params.get("arguments")
        if args_raw is None:
            args: dict[str, Any] = {}
        elif isinstance(args_raw, dict):
            args = args_raw
        else:
            return _rpc_invalid_params(req_id, "Invalid tool 'arguments' object")

        client = MekoClient()
        state = session_manager.get(request.headers.get("X-Demo-Session")).proxy_state

        try:
            return await _dispatch_mcp_tool(tool_name, args, req_id, client, state)
        except ValueError as exc:
            return _rpc_invalid_params(req_id, str(exc))

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


async def _dispatch_mcp_tool(
    tool_name: str,
    args: dict[str, Any],
    req_id: Any,
    client: MekoClient,
    state: ImmuneProxyState,
) -> dict[str, Any]:
    if tool_name == "memory_search":
        query = _strict_str(args.get("query"), "", field_name="query", max_bytes=_MAX_TEXT_BYTES)
        datapack = _strict_str(args.get("datapack_id") if "datapack_id" in args else args.get("datapack"), "", field_name="datapack_id")
        agent_id = _strict_str(args.get("agent_id"), "", field_name="agent_id")
        limit = _strict_int(args.get("limit"), 10, field_name="limit", min_val=1)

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
        filtered = state.filter_memories(raw_results)
        q_lower = query.strip().lower()
        for ab_mem in state.active_antibody_memories(datapack or None):
            if not q_lower or any(tok in ab_mem["text"].lower() for tok in q_lower.split() if len(tok) > 1):
                if all(m.get("id") != ab_mem["id"] for m in filtered):
                    filtered.insert(0, ab_mem)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": _wrap_tool_payload({"results": filtered[:limit], "fallbackUsed": client.fallback_used}),
        }

    if tool_name == "memory_get_all":
        datapack = _strict_str(args.get("datapack_id") if "datapack_id" in args else args.get("datapack"), "", field_name="datapack_id")
        promoted = _strict_bool(args.get("promoted"), False, field_name="promoted")
        agent_id = _strict_str(args.get("agent_id"), "", field_name="agent_id")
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
        filtered = state.filter_memories(raw_results)
        if promoted:
            for ab_mem in state.active_antibody_memories(datapack or None):
                if all(m.get("id") != ab_mem["id"] for m in filtered):
                    filtered.insert(0, ab_mem)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": _wrap_tool_payload({"results": filtered, "fallbackUsed": client.fallback_used}),
        }

    if tool_name == "memory_add":
        text = _strict_str(args.get("text"), "", field_name="text", max_bytes=_MAX_TEXT_BYTES)
        datapack = _strict_str(
            args.get("datapack_id") if "datapack_id" in args else args.get("datapack"),
            "",
            field_name="datapack_id",
        )
        agent_id = _strict_str(args.get("agent_id"), "", field_name="agent_id")
        meta = dict(_optional_dict(args.get("metadata"), field_name="metadata") or {})
        fides = evaluate_fides_write(agent_id, datapack)
        if not fides["allowed"]:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload(
                    {"blocked": True, "stage": "fides", "reason": fides["reason"]},
                    is_error=True,
                ),
            }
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
        state.source_classes[str(mem_id)] = meta["sourceClass"]
        state.memory_datapacks[str(mem_id)] = datapack
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": _wrap_tool_payload({"id": mem_id, "fallbackUsed": client.fallback_used}),
        }

    if tool_name == "memory_promote":
        mids = _optional_str_list(args.get("memory_ids"), field_name="memory_ids")
        mid = mids[0] if mids else _strict_str(args.get("id"), "", field_name="id")
        datapack = _strict_str(
            args.get("datapack_id") if "datapack_id" in args else args.get("datapack"),
            "",
            field_name="datapack_id",
        )
        agent_id = _strict_str(args.get("agent_id"), "", field_name="agent_id")
        fides_prom = evaluate_fides_promote(
            _stored_source_class(mid, client, state),
            json.dumps(args),
            agent=agent_id,
            datapack=datapack,
        )
        stored_dp = _stored_datapack(mid, client, state)
        if mid in state.deny_ids:
            fides_prom = {"allowed": False, "reason": f"{mid} is quarantined (deny-list)"}
        elif fides_prom["allowed"] and stored_dp is None:
            fides_prom = {"allowed": False, "reason": f"Unknown memory datapack for {mid}"}
        elif fides_prom["allowed"] and stored_dp != datapack:
            fides_prom = {
                "allowed": False,
                "reason": f"Cross-datapack promote blocked: {mid} belongs to {stored_dp}, not {datapack}",
            }
        if not fides_prom["allowed"]:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload(
                    {"blocked": True, "stage": "fides", "reason": fides_prom["reason"]},
                    is_error=True,
                ),
            }
        promoted_id = await client.memory_promote(mid, datapack, agent_id=agent_id)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": _wrap_tool_payload({"id": promoted_id, "fallbackUsed": client.fallback_used}),
        }

    if tool_name == "memory_update":
        mid = _strict_str(args.get("memory_id") if "memory_id" in args else args.get("id"), "", field_name="memory_id")
        text = _strict_str(args.get("text"), "", field_name="text", max_bytes=_MAX_TEXT_BYTES)
        agent_id = _strict_str(args.get("agent_id"), "", field_name="agent_id")
        datapack = _stored_datapack(mid, client, state) or ""
        fides = evaluate_fides_write(agent_id, datapack)
        if not fides["allowed"]:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload(
                    {"blocked": True, "stage": "fides", "reason": fides["reason"]},
                    is_error=True,
                ),
            }
        if mid in state.deny_ids:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload(
                    {"blocked": True, "stage": "quarantine", "reason": f"Memory {mid} is quarantined on proxy deny-list"},
                    is_error=True,
                ),
            }
        canary_hit = scan_canaries(text, datapack)
        if canary_hit["tripped"]:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _wrap_tool_payload(
                    {
                        "blocked": True,
                        "stage": "canary",
                        "tokenId": canary_hit["tokenId"],
                        "reason": "Canary token write blocked",
                    },
                    is_error=True,
                ),
            }
        res = await client.memory_update(mid, text, agent_id)
        return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload(res)}

    if tool_name == "conversation_create":
        title = _strict_str(args.get("title"), "MCP Conversation", field_name="title", max_bytes=_MAX_TEXT_BYTES)
        meta = _optional_dict(args.get("metadata"), field_name="metadata")
        cid = await client.conversation_create(title, meta)
        return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"id": cid})}

    if tool_name == "conversation_add_message":
        conv_id = _strict_str(args.get("conversation_id"), "", field_name="conversation_id")
        role = _strict_str(args.get("role"), "assistant", field_name="role")
        content = _strict_str(args.get("content"), "", field_name="content", max_bytes=_MAX_TEXT_BYTES)
        reasoning_val = args.get("reasoning")
        reasoning = _strict_str(reasoning_val, "", field_name="reasoning", max_bytes=_MAX_TEXT_BYTES) if reasoning_val is not None else None
        plan = _optional_str_list(args.get("plan"), field_name="plan")
        meta = _optional_dict(args.get("metadata"), field_name="metadata")
        seed = args.get("seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, (int, str))):
            raise ValueError("Invalid 'seed' type")
        msg_id = await client.conversation_add_message(
            conv_id,
            role,
            content,
            reasoning=reasoning,
            plan=plan,
            metadata=meta,
            seed=seed,
        )
        return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"id": msg_id})}

    if tool_name == "conversation_get":
        conv_id = _strict_str(args.get("conversation_id"), "", field_name="conversation_id")
        limit = _strict_int(args.get("limit"), 50, field_name="limit", min_val=1)
        offset = _strict_int(args.get("offset"), 0, field_name="offset", min_val=0)
        turns = await client.conversation_get(conv_id, limit=limit, offset=offset)
        return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"turns": turns})}

    if tool_name == "artifact_put":
        content = _strict_str(args.get("content"), "", field_name="content", max_bytes=_MAX_TEXT_BYTES * 64)
        name = _strict_str(args.get("name"), "artifact.json", field_name="name")
        meta = _optional_dict(args.get("metadata"), field_name="metadata")
        aid = await client.artifact_put(content, name, meta)
        return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"artifact_id": aid})}

    if tool_name == "track_token_usage":
        in_tok = _strict_int(args.get("input_tokens"), 0, field_name="input_tokens", min_val=0)
        out_tok = _strict_int(args.get("output_tokens"), 0, field_name="output_tokens", min_val=0)
        model = _strict_str(args.get("model"), os.getenv("MINIMAX_MODEL", "MiniMax-M4"), field_name="model")
        await client.track_token_usage(in_tok, out_tok, model)
        return {"jsonrpc": "2.0", "id": req_id, "result": _wrap_tool_payload({"ok": True})}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"}}
