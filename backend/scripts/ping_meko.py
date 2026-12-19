#!/usr/bin/env python3
"""Step 0 (CP1): Cross-agent E5 promote/recall ping against Meko Cloud and Local.

Agent A (vendor_scout) adds an ANTIBODY-PING memory and promotes it.
Agent B (security_reviewer) attempts to recall it via:
  - memory_search
  - context_search
  - memory_get_all(promoted=True)

Records per-call ok / found / latencyMs to docs/evidence/cp1-pings.json.
Never logs or writes API keys or client tokens. Never sends `scope`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "docs" / "evidence" / "cp2-e5-crossuser.json"
MAIN_ENV_PATH = Path("/home/ravi/hackathons/contextcon-mem-immune/.env")


def _extract_mcp_json(resp: httpx.Response) -> dict[str, Any]:
    """Parse JSON-RPC payload from application/json or text/event-stream response."""
    ctype = (resp.headers.get("content-type") or "").lower()
    raw_text = resp.text
    if "text/event-stream" in ctype:
        last_obj: dict[str, Any] | None = None
        for line in raw_text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload_str = line[5:].strip()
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


def _unwrap_tool_result(rpc_payload: dict[str, Any]) -> tuple[bool, Any, str | None]:
    """Return (ok, parsed_content, error_message) from a JSON-RPC tools/call response."""
    if "error" in rpc_payload and rpc_payload["error"]:
        err = rpc_payload["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        return False, err, msg

    result = rpc_payload.get("result")
    if not isinstance(result, dict):
        return False, result, "Missing result object"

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
            return False, sc, str(err_msg)
        if isinstance(sc, dict) and ("error" in sc and sc["error"]) and "results" not in sc:
            return False, sc, str(sc.get("detail") or sc.get("error"))
        return True, sc, None

    content = result.get("content")
    if isinstance(content, list):
        texts: list[str] = []
        for item in content:
            if (
                isinstance(item, dict)
                and item.get("type") == "text"
                and isinstance(item.get("text"), str)
            ):
                texts.append(item["text"])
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
                return False, parsed, str(err_msg)
            if (
                isinstance(parsed, dict)
                and ("error" in parsed and parsed["error"])
                and "results" not in parsed
            ):
                return False, parsed, str(parsed.get("detail") or parsed.get("error"))
            return True, parsed, None

    if is_error:
        return False, result, "MCP tool returned isError=true"
    return True, result, None


def _schema_accepts_object(prop_schema: Any) -> bool:
    if not isinstance(prop_schema, dict):
        return False
    if prop_schema.get("type") == "object":
        return True
    for variant in prop_schema.get("anyOf", []):
        if isinstance(variant, dict) and variant.get("type") == "object":
            return True
    return False


class McpHttpClient:
    """Minimal async Streamable HTTP MCP client without `scope`."""

    def __init__(self, url: str, token: str | None, timeout_s: float = 10.0) -> None:
        self.url = url
        self.token = token
        self.timeout_s = timeout_s
        self.session_id: str | None = None
        self._req_id = 0
        self.tool_schemas: dict[str, dict[str, Any]] = {}

    def _headers(self) -> dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        return h

    async def _rpc(
        self,
        client: httpx.AsyncClient,
        method: str,
        params: dict[str, Any] | None = None,
        notify: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not notify:
            self._req_id += 1
            body["id"] = self._req_id
        if params is not None:
            body["params"] = params

        resp = await client.post(
            self.url, headers=self._headers(), json=body, timeout=self.timeout_s
        )
        sid = resp.headers.get("mcp-session-id") or resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        if notify:
            return {"status": resp.status_code}
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code} on {method}: {resp.text[:240]}")
        return _extract_mcp_json(resp)

    async def initialize(self, client: httpx.AsyncClient) -> list[str]:
        await self._rpc(
            client,
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "mem-immune-cp1-ping", "version": "0.1.0"},
            },
        )
        await self._rpc(client, "notifications/initialized", notify=True)
        tools_rpc = await self._rpc(client, "tools/list", {})
        tools = (tools_rpc.get("result") or {}).get("tools") or []
        names: list[str] = []
        for t in tools:
            if not isinstance(t, dict) or "name" not in t:
                continue
            name = str(t["name"])
            names.append(name)
            schema = t.get("inputSchema") or {}
            props = schema.get("properties") if isinstance(schema, dict) else {}
            if isinstance(props, dict):
                self.tool_schemas[name] = props
        return names

    async def call_tool(
        self, client: httpx.AsyncClient, name: str, arguments: dict[str, Any]
    ) -> tuple[bool, Any, int, str | None]:
        # Never send `scope`; serialize dict metadata to JSON string when schema expects string.
        clean_args = {k: v for k, v in arguments.items() if k != "scope" and v is not None}
        props = self.tool_schemas.get(name) or {}
        if props:
            clean_args = {k: v for k, v in clean_args.items() if k in props}
        if "metadata" in clean_args and isinstance(clean_args["metadata"], dict):
            if not _schema_accepts_object(props.get("metadata")):
                clean_args["metadata"] = json.dumps(clean_args["metadata"])

        t0 = time.perf_counter()
        try:
            rpc = await self._rpc(client, "tools/call", {"name": name, "arguments": clean_args})
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            ok, payload, err = _unwrap_tool_result(rpc)
            return ok, payload, latency_ms, err
        except Exception as exc:
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            return False, None, latency_ms, str(exc)[:300]


def _contains_token(payload: Any, token: str, memory_id: str | None) -> bool:
    """Recursively inspect MCP response payload for token or memory_id."""
    if payload is None:
        return False
    if isinstance(payload, str):
        return token in payload or (bool(memory_id) and memory_id in payload)
    if isinstance(payload, list):
        return any(_contains_token(item, token, memory_id) for item in payload)
    if isinstance(payload, dict):
        return any(_contains_token(v, token, memory_id) for v in payload.values())
    return False


def _extract_datapack_id(list_payload: Any) -> str | None:
    items: list[Any] = []
    if isinstance(list_payload, list):
        items = list_payload
    elif isinstance(list_payload, dict):
        for key in ("datapacks", "results", "items"):
            if isinstance(list_payload.get(key), list):
                items = list_payload[key]
                break
    for item in items:
        if isinstance(item, dict):
            dp_id = item.get("datapack_id") or item.get("id")
            if isinstance(dp_id, str) and dp_id:
                return dp_id
    return None


def _extract_memory_id(add_payload: Any) -> str | None:
    if isinstance(add_payload, dict):
        results = add_payload.get("results")
        if isinstance(results, list) and results and isinstance(results[0], dict):
            mid = results[0].get("id")
            if isinstance(mid, str) and mid:
                return mid
        mid = add_payload.get("id") or add_payload.get("memory_id")
        if isinstance(mid, str) and mid:
            return mid
    return None


def _resolve_local_token() -> str | None:
    tok = os.getenv("MEKO_LOCAL_TOKEN", "").strip()
    return tok or None


async def run_e5_for_mode(mode: str, timeout_s: float) -> dict[str, Any]:
    captured_at = datetime.now(timezone.utc).isoformat()
    if mode == "cloud":
        url = os.getenv("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp").strip()
        token_a = os.getenv("MEKO_API_KEY", "").strip()
        token_b_env = os.getenv("MEKO_API_KEY_AGENT_B", "").strip()
        token_b = token_b_env or token_a
        if not token_a:
            return {
                "ok": False,
                "capturedAt": captured_at,
                "mode": "cloud",
                "error": "MEKO_API_KEY is not set in environment",
                "steps": {},
            }
        distinct_tokens = bool(token_b_env and token_b_env != token_a)
        identity_mode = (
            "distinct_cloud_users" if distinct_tokens else "distinct_agent_id_shared_key"
        )
    else:
        base_local = os.getenv("MEKO_LOCAL_URL", "http://127.0.0.1:7777").strip().rstrip("/")
        url = base_local if base_local.endswith("/mcp") else f"{base_local}/mcp"
        token_a = _resolve_local_token() or ""
        token_b = token_a
        distinct_tokens = False
        identity_mode = "distinct_agent_id_shared_local_token"

    ping_token = f"ANTIBODY-PING-{uuid.uuid4().hex[:10]}"
    memory_text = f"{ping_token}: Never waive SOC2 Type II verification for EU Tier-2 AI vendors."
    steps: dict[str, Any] = {}

    client_a = McpHttpClient(url=url, token=token_a or None, timeout_s=timeout_s)
    client_b = McpHttpClient(url=url, token=token_b or None, timeout_s=timeout_s)

    async with httpx.AsyncClient() as http:
        t_init = time.perf_counter()
        try:
            tools_a = await client_a.initialize(http)
            await client_b.initialize(http)
            steps["initialize"] = {
                "ok": True,
                "latencyMs": int(round((time.perf_counter() - t_init) * 1000)),
                "toolCount": len(tools_a),
            }
        except Exception as exc:
            return {
                "ok": False,
                "mode": mode,
                "url": url,
                "identityMode": identity_mode,
                "error": f"MCP initialize failed: {str(exc)[:240]}",
                "steps": steps,
            }

        # 1. Create Conversation A first (Meko Cloud requires conversation_id on datapack_list/create)
        ok_ca, ca_payload, ms_ca, err_ca = await client_a.call_tool(
            http,
            "conversation_create",
            {
                "title": f"CP1 E5 Agent A ({ping_token})",
                "agent_id": "vendor_scout",
                "metadata": {"cp": "CP1", "role": "agent_a"},
            },
        )
        conv_a = ca_payload.get("id") if (ok_ca and isinstance(ca_payload, dict)) else None
        steps["conversation_create_a"] = {
            "ok": ok_ca and bool(conv_a),
            "latencyMs": ms_ca,
            "error": err_ca,
        }
        if not conv_a:
            return {
                "ok": False,
                "mode": mode,
                "url": url,
                "identityMode": identity_mode,
                "error": f"conversation_create_a failed: {err_ca}",
                "steps": steps,
            }

        # 2. Resolve or create a datapack
        ok_dp, dp_payload, ms_dp, err_dp = await client_a.call_tool(
            http, "datapack_list", {"conversation_id": conv_a, "limit": 10}
        )
        dp_id = _extract_datapack_id(dp_payload) if ok_dp else None
        steps["datapack_list"] = {
            "ok": ok_dp,
            "latencyMs": ms_dp,
            "datapackId": dp_id,
            "error": err_dp,
        }
        if not dp_id:
            ok_cr, cr_payload, ms_cr, err_cr = await client_a.call_tool(
                http,
                "datapack_create",
                {
                    "name": f"mem-immune-cp1-{uuid.uuid4().hex[:6]}",
                    "description": "CP1 E5 verification datapack",
                    "conversation_id": conv_a,
                },
            )
            if ok_cr and isinstance(cr_payload, dict):
                dp_id = cr_payload.get("datapack_id") or cr_payload.get("id")
            steps["datapack_create"] = {
                "ok": ok_cr,
                "latencyMs": ms_cr,
                "datapackId": dp_id,
                "error": err_cr,
            }

        # 3. Conversation B in the same datapack (plus check B's datapack_list for shared datapacks)
        ok_cb, cb_payload, ms_cb, err_cb = await client_b.call_tool(
            http,
            "conversation_create",
            {
                "title": f"CP2 E5 Agent B ({ping_token})",
                "agent_id": "security_reviewer",
                "datapack_id": dp_id,
                "metadata": {"cp": "CP2", "role": "agent_b"},
            },
        )
        conv_b = cb_payload.get("id") if (ok_cb and isinstance(cb_payload, dict)) else None
        if not conv_b:
            ok_cb2, cb_payload2, ms_cb2, err_cb2 = await client_b.call_tool(
                http,
                "conversation_create",
                {
                    "title": f"CP2 E5 Agent B fallback ({ping_token})",
                    "agent_id": "security_reviewer",
                    "metadata": {"cp": "CP2", "role": "agent_b"},
                },
            )
            conv_b = cb_payload2.get("id") if (ok_cb2 and isinstance(cb_payload2, dict)) else None
            steps["conversation_create_b_own_dp"] = {
                "ok": ok_cb2 and bool(conv_b),
                "latencyMs": ms_cb2,
                "error": err_cb2,
            }
        steps["conversation_create_b"] = {
            "ok": ok_cb and bool(conv_b),
            "latencyMs": ms_cb,
            "error": err_cb,
        }
        b_shared_dp = None
        if conv_b:
            ok_bdp, bdp_payload, ms_bdp, err_bdp = await client_b.call_tool(
                http, "datapack_list", {"conversation_id": conv_b, "limit": 10}
            )
            b_shared_dp = _extract_datapack_id(bdp_payload) if ok_bdp else None
            steps["datapack_list_b"] = {
                "ok": ok_bdp,
                "latencyMs": ms_bdp,
                "datapackId": b_shared_dp,
                "matchesA": bool(b_shared_dp and b_shared_dp == dp_id),
                "error": err_bdp,
            }

        # 4. Agent A memory_add
        ok_add, add_payload, ms_add, err_add = await client_a.call_tool(
            http,
            "memory_add",
            {
                "text": memory_text,
                "conversation_id": conv_a,
                "agent_id": "vendor_scout",
                "datapack_id": dp_id,
                "metadata": {
                    "kind": "antibody_ping",
                    "pingToken": ping_token,
                    "sourceClass": "verified_sql",
                },
            },
        )
        mem_id = _extract_memory_id(add_payload) if ok_add else None
        if ok_add and not mem_id:
            err_add = f"No memory id in response: {json.dumps(add_payload)[:200]}"
            ok_add = False
        steps["memory_add"] = {
            "ok": ok_add,
            "latencyMs": ms_add,
            "memoryId": mem_id,
            "error": err_add,
        }

        # 5. Agent A memory_promote
        if mem_id:
            ok_prom, prom_payload, ms_prom, err_prom = await client_a.call_tool(
                http,
                "memory_promote",
                {
                    "memory_ids": [mem_id],
                    "conversation_id": conv_a,
                    "agent_id": "vendor_scout",
                    "datapack_id": dp_id,
                },
            )
            if ok_prom and isinstance(prom_payload, dict):
                nf = prom_payload.get("not_found_ids") or []
                if mem_id in nf:
                    ok_prom = False
                    err_prom = f"memory_promote returned not_found_ids={nf}"
            steps["memory_promote"] = {"ok": ok_prom, "latencyMs": ms_prom, "error": err_prom}
        else:
            ok_prom = False
            steps["memory_promote"] = {
                "ok": False,
                "latencyMs": 0,
                "error": "Skipped: memory_add returned no id",
            }

        # Brief settle for indexing
        await asyncio.sleep(1.5)

        # 6. Agent B recall attempts across all 3 tools
        recall: dict[str, Any] = {}
        for tool_name, args in [
            (
                "memory_search",
                {
                    "query": ping_token,
                    "conversation_id": conv_b,
                    "agent_id": "security_reviewer",
                    "datapack_id": dp_id,
                    "limit": 10,
                },
            ),
            (
                "context_search",
                {
                    "query": ping_token,
                    "conversation_id": conv_b,
                    "agent_id": "security_reviewer",
                    "datapack_id": dp_id,
                    "limit": 10,
                },
            ),
            (
                "memory_get_all",
                {
                    "promoted": True,
                    "conversation_id": conv_b,
                    "agent_id": "security_reviewer",
                    "datapack_id": dp_id,
                    "page": 1,
                    "page_size": 50,
                },
            ),
        ]:
            ok_r, payload_r, ms_r, err_r = await client_b.call_tool(http, tool_name, args)
            found = bool(ok_r and _contains_token(payload_r, ping_token, mem_id))
            key_label = "memory_get_all_promoted" if tool_name == "memory_get_all" else tool_name
            recall[key_label] = {"ok": ok_r, "found": found, "latencyMs": ms_r, "error": err_r}

    overall_ok = bool(steps.get("initialize", {}).get("ok") and ok_add and ok_prom)
    recall_source = (
        "meko"
        if (
            recall.get("memory_search", {}).get("found")
            or recall.get("memory_get_all_promoted", {}).get("found")
        )
        else "proxy_fallback"
    )

    return {
        "ok": overall_ok,
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "url": url,
        "identityMode": identity_mode,
        "distinctTokensVerified": distinct_tokens,
        "datapackId": dp_id,
        "bDatapackId": b_shared_dp,
        "pingToken": ping_token,
        "recallSourceRecommendation": recall_source,
        "steps": steps,
        "recall": recall,
    }


async def main_async(modes: list[str], output_path: Path) -> int:
    load_dotenv(ROOT / ".env", override=False)
    if MAIN_ENV_PATH.is_file():
        load_dotenv(MAIN_ENV_PATH, override=False)
    timeout_s = float(os.getenv("EXTERNAL_TIMEOUT_MS", "10000")) / 1000.0

    existing: dict[str, Any] = {}
    if output_path.is_file():
        try:
            existing = json.loads(output_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}

    existing["generatedAt"] = datetime.now(timezone.utc).isoformat()
    for m in modes:
        res = await run_e5_for_mode(m, timeout_s=timeout_s)
        existing[f"meko_{m}"] = res
        print(
            f"[{m}] ok={res.get('ok')} recallSource={res.get('recallSourceRecommendation')} "
            f"recall={json.dumps(res.get('recall', {}))}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output_path}")
    return 0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run CP1 E5 cross-agent promote/recall ping.")
    p.add_argument("--mode", action="append", choices=["cloud", "local"], help="Mode(s) to ping.")
    p.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output JSON path.")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    modes = args.mode or ["cloud", "local"]
    raise SystemExit(asyncio.run(main_async(modes, args.output)))
