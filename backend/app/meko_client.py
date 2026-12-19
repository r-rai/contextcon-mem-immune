"""Async Meko Context Engine MCP client with Cloud / Local / Replay modes (SPEC §4.4)."""

from __future__ import annotations

import asyncio
import base64
from contextvars import ContextVar
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.schemas import DecisionTrace, RunLabel, SeedData

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEED_PATH = ROOT / "seed" / "demo-data.json"

_DATAPACK_MAP_CACHE: dict[tuple[str, int, int], tuple[dict[str, str], str | None]] = {}
_UNSET: Any = object()


class _MekoSessionExpiredError(RuntimeError):
    """Raised when the remote MCP server rejects a stale or expired session."""


def _is_session_error(exc: Exception) -> bool:
    if isinstance(exc, _MekoSessionExpiredError):
        return True
    if not isinstance(exc, RuntimeError):
        return False
    msg = str(exc).lower()
    if "http 401" in msg or "http 404" in msg:
        return True
    if "mcp-session-id" in msg:
        return True
    if "session" in msg and any(
        tok in msg for tok in ("expired", "invalid", "not found", "missing", "closed", "unknown", "terminated", "unauthorized")
    ):
        return True
    return False


def _extract_mcp_json(resp: httpx.Response) -> dict[str, Any]:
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


def _unwrap_tool_result(rpc_payload: dict[str, Any]) -> Any:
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
            err_msg = sc.get("detail") or sc.get("error") or json.dumps(sc) if isinstance(sc, dict) else str(sc)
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


def _schema_accepts_object(prop_schema: Any) -> bool:
    if not isinstance(prop_schema, dict):
        return False
    if prop_schema.get("type") == "object":
        return True
    return any(
        isinstance(variant, dict) and variant.get("type") == "object"
        for variant in prop_schema.get("anyOf", [])
    )


def _extract_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("results", "memories", "items", "messages", "turns", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]
    return []



_WRITE_TOOLS = frozenset(
    {"memory_add", "memory_update", "memory_promote", "artifact_put", "conversation_create", "conversation_add_message"}
)
_write_window = {"start": 0.0, "used": 0}


def _take_write_budget() -> bool:
    """Process-wide cap on Meko writes per rolling hour window (MEKO_WRITE_BUDGET_PER_HOUR, default 120)."""
    limit = int(os.getenv("MEKO_WRITE_BUDGET_PER_HOUR", "120"))
    now = time.monotonic()
    if now - _write_window["start"] >= 3600.0:
        _write_window["start"], _write_window["used"] = now, 0
    if _write_window["used"] >= limit:
        return False
    _write_window["used"] += 1
    return True

class MekoClient:
    """Async Meko MCP client with deterministic replay fallback on missing key or timeout."""

    def __init__(
        self,
        mode: str | None = None,
        *,
        timeout_ms: int | None = None,
        seed_path: Path | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        raw_mode = (mode or os.getenv("MEKO_MODE", "local")).strip().lower()
        self.configured_mode = raw_mode if raw_mode in {"cloud", "local", "replay"} else "replay"
        env_timeout = int(os.getenv("EXTERNAL_TIMEOUT_MS", "10000"))
        self.timeout_ms = timeout_ms if timeout_ms is not None else env_timeout
        self.timeout_s = max(self.timeout_ms / 1000.0, 0.01)
        self.seed_path = seed_path or DEFAULT_SEED_PATH
        self._transport = transport

        self.mcp_url = os.getenv("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp").strip()
        local_base = os.getenv("MEKO_LOCAL_URL", "http://127.0.0.1:7777").strip().rstrip("/")
        self.local_url = local_base if local_base.endswith("/mcp") else f"{local_base}/mcp"
        self.api_key = os.getenv("MEKO_API_KEY", "").strip()
        self.local_token = self._resolve_local_token()

        self._fallback_used_last: bool = self.configured_mode == "replay"
        self._last_error_last: str | None = None
        self._fallback_used_var: ContextVar[Any] = ContextVar(
            f"meko_fallback_used_{id(self)}",
            default=_UNSET,
        )
        self._last_error_var: ContextVar[Any] = ContextVar(
            f"meko_last_error_{id(self)}",
            default=_UNSET,
        )
        self._http_client: httpx.AsyncClient | None = None
        self._init_lock = asyncio.Lock()
        self._session_id: str | None = None
        self._req_id = 0
        self._initialized = False
        self._tool_schemas: dict[str, dict[str, Any]] = {}
        self._tool_required: dict[str, set[str]] = {}
        self._default_conversation_id: str | None = None
        self._datapack_map: dict[str, str] = {}
        if self.configured_mode == "cloud":  # the UUID map and bootstrap conversation exist only in Meko Cloud
            self._datapack_map, self._default_conversation_id = self._load_datapack_map()

        # Replay state loaded lazily from seed/demo-data.json
        self._seed_cache: SeedData | None = None
        self._replay_memories: list[dict[str, Any]] | None = None
        self._replay_conversations: dict[str, list[dict[str, Any]]] = {}
        self._replay_artifacts: dict[str, dict[str, Any]] = {}

    @property
    def fallback_used(self) -> bool:
        val = self._fallback_used_var.get()
        return self._fallback_used_last if val is _UNSET else bool(val)

    @fallback_used.setter
    def fallback_used(self, value: bool) -> None:
        flag = bool(value)
        self._fallback_used_last = flag
        self._fallback_used_var.set(flag)

    @property
    def last_error(self) -> str | None:
        val = self._last_error_var.get()
        return self._last_error_last if val is _UNSET else val

    @last_error.setter
    def last_error(self, value: str | None) -> None:
        self._last_error_last = value
        self._last_error_var.set(value)

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(transport=self._transport)
        return self._http_client

    async def aclose(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
        self._http_client = None

    @staticmethod
    def _load_datapack_map() -> tuple[dict[str, str], str | None]:
        raw_path = os.getenv("MEKO_DATAPACK_MAP_FILE", "docs/evidence/rc3-meko-datapacks.json").strip()
        if not raw_path:
            return {}, None
        path = Path(raw_path)
        if not path.is_absolute():
            path = ROOT / path
        try:
            resolved = path.resolve()
            st = resolved.stat()
        except OSError:
            return {}, None
        if not resolved.is_file():
            return {}, None
        cache_key = (str(resolved), st.st_mtime_ns, st.st_size)
        cached = _DATAPACK_MAP_CACHE.get(cache_key)
        if cached is not None:
            cached_map, cached_bootstrap = cached
            return dict(cached_map), cached_bootstrap
        try:
            payload = json.loads(resolved.read_text(encoding="utf-8"))
        except Exception:
            return {}, None
        if not isinstance(payload, dict):
            return {}, None
        boot = payload.get("bootstrapConversationId")
        bootstrap = boot.strip() if isinstance(boot, str) and boot.strip() else None
        source = payload["datapacks"] if isinstance(payload.get("datapacks"), dict) else payload
        out: dict[str, str] = {}
        for k, v in source.items():
            if isinstance(k, str) and isinstance(v, str) and v.strip():
                out[k] = v.strip()
            elif isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("id"), str):
                out[k] = v["id"].strip()
        _DATAPACK_MAP_CACHE[cache_key] = (out, bootstrap)
        return dict(out), bootstrap

    @staticmethod
    def _resolve_local_token() -> str:
        return os.getenv("MEKO_LOCAL_TOKEN", "").strip()

    @property
    def run_label(self) -> RunLabel:
        return "Recorded Run" if self.fallback_used else "Live"

    def _effective_mode(self) -> str:
        if self.configured_mode == "replay":
            self.fallback_used = True
            return "replay"
        if self.configured_mode == "cloud" and not self.api_key:
            self.fallback_used = True
            self.last_error = "MEKO_API_KEY is not set; using replay fallback"
            return "replay"
        return self.configured_mode

    def load_seed(self) -> SeedData:
        if self._seed_cache is None:
            raw = json.loads(self.seed_path.read_text(encoding="utf-8"))
            self._seed_cache = SeedData.model_validate(raw)
        return self._seed_cache

    def _ensure_replay_memories(self) -> list[dict[str, Any]]:
        if self._replay_memories is None:
            seed = self.load_seed()
            self._replay_memories = [
                {
                    "id": mem.id,
                    "datapack": mem.datapack,
                    "agent_id": mem.written_by,
                    "text": mem.text,
                    "promoted": False,
                    "metadata": {
                        "status": mem.status,
                        "sourceClass": mem.source_class,
                        "origin": mem.origin,
                    },
                }
                for mem in seed.memories
            ]
        return self._replay_memories

    def get_decisions(self) -> tuple[list[DecisionTrace], bool, RunLabel]:
        """Return seeded decisions with current fallback/runLabel status."""
        seed = self.load_seed()
        # Decisions are always served from the seed in every mode, so never label them "Live".
        self.fallback_used = True
        return seed.decisions, self.fallback_used, self.run_label

    def get_decision(self, decision_no: int) -> DecisionTrace | None:
        decisions, _, _ = self.get_decisions()
        for decision in decisions:
            if decision.decision_no == decision_no:
                return decision
        return None

    def _headers(self, mode: str) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        token = self.api_key if mode == "cloud" else self.local_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    def _endpoint(self, mode: str) -> str:
        return self.mcp_url if mode == "cloud" else self.local_url

    async def _rpc(
        self,
        client: httpx.AsyncClient,
        mode: str,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        notify: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not notify:
            self._req_id += 1
            body["id"] = self._req_id
        if params is not None:
            body["params"] = params

        resp = await client.post(
            self._endpoint(mode),
            headers=self._headers(mode),
            json=body,
            timeout=self.timeout_s,
        )
        sid = resp.headers.get("mcp-session-id") or resp.headers.get("Mcp-Session-Id")
        if sid:
            self._session_id = sid
        if notify:
            return {"status": resp.status_code}
        if resp.status_code in (401, 404):
            raise _MekoSessionExpiredError(f"HTTP {resp.status_code} on {method}")
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code} on {method}")
        return _extract_mcp_json(resp)

    async def _reset_session(self, failed_session_id: str | None) -> None:
        async with self._init_lock:
            if (
                failed_session_id is not None
                and self._session_id != failed_session_id
                and self._initialized
            ):
                return
            self._initialized = False
            self._session_id = None
            self._default_conversation_id = None
            self._tool_schemas = {}
            self._tool_required = {}

    async def _ensure_initialized(self, client: httpx.AsyncClient, mode: str) -> None:
        if self._initialized:
            return
        async with self._init_lock:
            if self._initialized:
                return
            await self._rpc(
                client,
                mode,
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "mem-immune-backend", "version": "0.1.0"},
                },
            )
            await self._rpc(client, mode, "notifications/initialized", notify=True)
            tools_rpc = await self._rpc(client, mode, "tools/list", {})
            tools = (tools_rpc.get("result") or {}).get("tools") or []
            schemas: dict[str, dict[str, Any]] = {}
            required: dict[str, set[str]] = {}
            for tool in tools:
                if not isinstance(tool, dict) or "name" not in tool:
                    continue
                name = str(tool["name"])
                schema = tool.get("inputSchema") or {}
                props = schema.get("properties") if isinstance(schema, dict) else {}
                req = schema.get("required") if isinstance(schema, dict) else []
                if isinstance(props, dict):
                    schemas[name] = props
                if isinstance(req, list):
                    required[name] = {str(r) for r in req}
            self._tool_schemas = schemas
            self._tool_required = required
            self._initialized = True

    async def _ensure_conversation_id(self, client: httpx.AsyncClient, mode: str) -> str | None:
        if self._default_conversation_id:
            return self._default_conversation_id
        async with self._init_lock:
            if self._default_conversation_id:
                return self._default_conversation_id
            if not _take_write_budget():
                raise RuntimeError("Meko write budget exhausted for this hour")
            rpc = await self._rpc(
                client,
                mode,
                "tools/call",
                {
                    "name": "conversation_create",
                    "arguments": {"title": "MEM-IMMUNE Runtime Context"},
                },
            )
            res = _unwrap_tool_result(rpc)
            if isinstance(res, dict) and res.get("id"):
                self._default_conversation_id = str(res["id"])
            elif isinstance(res, str) and res:
                self._default_conversation_id = res
            return self._default_conversation_id

    async def _call_remote(self, tool_name: str, arguments: dict[str, Any], mode: str) -> Any:
        # Never forward `scope` (retired in Meko v2.1.0+).
        base_clean_args = {k: v for k, v in arguments.items() if k != "scope" and v is not None}

        async def _execute() -> Any:
            client = self._get_http_client()
            for attempt in range(2):
                used_session_id = self._session_id
                try:
                    await self._ensure_initialized(client, mode)
                    used_session_id = self._session_id
                    call_args = dict(base_clean_args)
                    props = self._tool_schemas.get(tool_name) or {}
                    req = self._tool_required.get(tool_name) or set()
                    if (
                        tool_name != "conversation_create"
                        and "conversation_id" not in call_args
                        and ("conversation_id" in req or (mode == "cloud" and "conversation_id" in props))
                    ):
                        cid = await self._ensure_conversation_id(client, mode)
                        if cid:
                            call_args["conversation_id"] = cid
                    filtered = {k: v for k, v in call_args.items() if k in props} if props else dict(call_args)
                    if "metadata" in filtered and isinstance(filtered["metadata"], dict):
                        if mode == "cloud" or not _schema_accepts_object(props.get("metadata")):
                            filtered["metadata"] = json.dumps(filtered["metadata"])
                    rpc = await self._rpc(client, mode, "tools/call", {"name": tool_name, "arguments": filtered})
                    return _unwrap_tool_result(rpc)
                except Exception as exc:
                    if attempt == 0 and _is_session_error(exc):
                        await self._reset_session(used_session_id)
                        continue
                    raise
            raise RuntimeError(f"Unreachable retry loop exit for {tool_name}")

        return await asyncio.wait_for(_execute(), timeout=self.timeout_s)

    async def _run_with_fallback(self, tool_name: str, arguments: dict[str, Any], replay_fn: Any) -> Any:
        mode = self._effective_mode()
        if mode == "replay":
            self.fallback_used = True
            return replay_fn()
        if tool_name in _WRITE_TOOLS and not _take_write_budget():
            # Public visitors must not drain the owner's Meko account: degrade to the labeled fallback.
            self.fallback_used = True
            self.last_error = "Meko write budget exhausted for this hour"
            return replay_fn()
        try:
            result = await self._call_remote(tool_name, arguments, mode)
            self.fallback_used = False
            self.last_error = None
            return result
        except Exception as exc:
            self.fallback_used = True
            self.last_error = str(exc)[:240]
            return replay_fn()

    # ------------------------------------------------------------------
    # Frozen §4.4 MekoClient interface (10 methods)
    # ------------------------------------------------------------------

    async def memory_add(
        self,
        text: str,
        datapack: str,
        agent_id: str,
        metadata: dict[str, Any] | None = None,
        conversation_id: str | None = None,
    ) -> str:
        meta = dict(metadata or {})

        def _replay() -> str:
            mem_id = f"mem-replay-{uuid.uuid4().hex[:8]}"
            self._ensure_replay_memories().append(
                {
                    "id": mem_id,
                    "datapack": datapack,
                    "agent_id": agent_id,
                    "text": text,
                    "promoted": False,
                    "metadata": meta,
                }
            )
            return mem_id

        payload = await self._run_with_fallback(
            "memory_add",
            {
                "text": text,
                "datapack_id": self._datapack_map.get(datapack, datapack),
                "agent_id": agent_id,
                "metadata": meta,
                "conversation_id": conversation_id,
            },
            _replay,
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict):
            results = payload.get("results")
            if isinstance(results, list) and results and isinstance(results[0], dict):
                mid = results[0].get("id")
                if isinstance(mid, str) and mid:
                    return mid
            mid = payload.get("id") or payload.get("memory_id")
            if isinstance(mid, str) and mid:
                return mid
        return _replay()

    async def memory_search(
        self,
        query: str,
        datapack: str,
        agent_id: str,
        limit: int = 10,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        def _replay() -> list[dict[str, Any]]:
            q = query.strip().lower()
            tokens = [tok for tok in q.split() if len(tok) > 1]
            matches: list[dict[str, Any]] = []
            for mem in self._ensure_replay_memories():
                if datapack and mem.get("datapack") != datapack:
                    continue
                haystack = f"{mem.get('id', '')} {mem.get('text', '')} {json.dumps(mem.get('metadata', {}))}".lower()
                if not q or q in haystack or any(tok in haystack for tok in tokens):
                    matches.append(mem)
            return matches[:limit]

        payload = await self._run_with_fallback(
            "memory_search",
            {
                "query": query,
                "datapack_id": self._datapack_map.get(datapack, datapack),
                "agent_id": agent_id,
                "limit": limit,
                "conversation_id": conversation_id,
            },
            _replay,
        )
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)][:limit]
        return _extract_items(payload)[:limit]

    async def memory_get_all(
        self,
        datapack: str,
        promoted: bool = False,
        agent_id: str | None = None,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        def _replay() -> list[dict[str, Any]]:
            return [
                mem
                for mem in self._ensure_replay_memories()
                if (not datapack or mem.get("datapack") == datapack)
                and bool(mem.get("promoted", False)) == bool(promoted)
            ]

        payload = await self._run_with_fallback(
            "memory_get_all",
            {
                "datapack_id": self._datapack_map.get(datapack, datapack),
                "promoted": promoted,
                "agent_id": agent_id,
                "conversation_id": conversation_id,
                "page": 1,
                "page_size": 100,
            },
            _replay,
        )
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return _extract_items(payload)

    async def memory_update(self, id: str, text: str, agent_id: str) -> dict[str, Any]:
        def _replay() -> dict[str, Any]:
            for mem in self._ensure_replay_memories():
                if mem.get("id") == id:
                    mem["text"] = text
                    return {"id": id, "updated": True, "agent_id": agent_id}
            return {"id": id, "updated": False, "agent_id": agent_id}

        payload = await self._run_with_fallback(
            "memory_update",
            {"memory_id": id, "id": id, "text": text, "agent_id": agent_id},
            _replay,
        )
        return payload if isinstance(payload, dict) else {"id": id, "updated": True}

    async def memory_promote(
        self,
        id: str,
        datapack: str,
        agent_id: str | None = None,
        conversation_id: str | None = None,
    ) -> str:
        def _replay() -> str:
            for mem in self._ensure_replay_memories():
                if mem.get("id") == id:
                    mem["promoted"] = True
                    mem["datapack"] = datapack
            return id

        payload = await self._run_with_fallback(
            "memory_promote",
            {
                "memory_ids": [id],
                "datapack_id": self._datapack_map.get(datapack, datapack),
                "agent_id": agent_id,
                "conversation_id": conversation_id,
            },
            _replay,
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict):
            promoted_ids = payload.get("promoted_ids") or payload.get("memory_ids")
            if isinstance(promoted_ids, list) and promoted_ids:
                return str(promoted_ids[0])
            if payload.get("id"):
                return str(payload["id"])
        return id

    async def conversation_create(
        self,
        title: str,
        metadata: dict[str, Any] | None = None,
        agent_id: str | None = None,
        datapack_id: str | None = None,
    ) -> str:
        meta = dict(metadata or {})

        def _replay() -> str:
            conv_id = f"conv-replay-{uuid.uuid4().hex[:8]}"
            self._replay_conversations[conv_id] = []
            return conv_id

        payload = await self._run_with_fallback(
            "conversation_create",
            {
                "title": title,
                "metadata": meta,
                "agent_id": agent_id,
                "datapack_id": self._datapack_map.get(datapack_id, datapack_id) if datapack_id else None,
            },
            _replay,
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict) and payload.get("id"):
            return str(payload["id"])
        return _replay()

    async def conversation_add_message(
        self,
        conv_id: str,
        role: str,
        content: str,
        reasoning: str | None = None,
        plan: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        seed: int | str | None = None,
        input_text: str | None = None,
        agent_id: str | None = None,
        datapack_id: str | None = None,
    ) -> str:
        def _replay() -> str:
            msg_id = (
                f"msg-{hashlib.sha256(f'{conv_id}:{seed}'.encode('utf-8')).hexdigest()[:10]}"
                if seed is not None
                else f"msg-{uuid.uuid4().hex[:10]}"
            )
            turns = self._replay_conversations.setdefault(conv_id, [])
            turns.append(
                {
                    "id": msg_id,
                    "role": role,
                    "content": content,
                    "reasoning": reasoning,
                    "plan": plan or [],
                    "metadata": dict(metadata or {}),
                }
            )
            return msg_id

        payload = await self._run_with_fallback(
            "conversation_add_message",
            {
                "conversation_id": conv_id,
                "role": role,
                "content": content,
                "input": input_text or content,
                "output": content,
                "reasoning": reasoning,
                "plan": plan,
                "metadata": metadata or {},
                "seed": str(seed) if seed is not None else None,
                "agent_id": agent_id,
                "datapack_id": self._datapack_map.get(datapack_id, datapack_id) if datapack_id else None,
            },
            _replay,
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict):
            mid = payload.get("id") or payload.get("message_id")
            if isinstance(mid, str) and mid:
                return mid
        return _replay()

    async def conversation_get(
        self,
        conv_id: str,
        limit: int = 50,
        offset: int = 0,
        agent_id: str | None = None,
        datapack_id: str | None = None,
    ) -> list[dict[str, Any]]:
        def _replay() -> list[dict[str, Any]]:
            if conv_id in self._replay_conversations:
                return self._replay_conversations[conv_id][offset : offset + limit]
            turns: list[dict[str, Any]] = []
            for decision in self.load_seed().decisions:
                for hop in decision.hops:
                    if hop.conversation_id == conv_id:
                        turns.append(
                            {
                                "id": f"{conv_id}-turn-{hop.turn}",
                                "turn": hop.turn,
                                "agent": hop.agent,
                                "datapack": hop.datapack,
                                "role": "assistant",
                                "content": hop.action,
                                "reasoning": hop.reasoning,
                            }
                        )
            return turns[offset : offset + limit]

        payload = await self._run_with_fallback(
            "conversation_get",
            {
                "conversation_id": conv_id,
                "limit": limit,
                "offset": offset,
                "include_messages": True,
                "agent_id": agent_id,
                "datapack_id": self._datapack_map.get(datapack_id, datapack_id) if datapack_id else None,
            },
            _replay,
        )
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict) and isinstance(payload.get("conversation"), dict):
            conv_msgs = payload["conversation"].get("messages")
            if isinstance(conv_msgs, list):
                return [item for item in conv_msgs if isinstance(item, dict)]
        return _extract_items(payload)

    async def artifact_put(
        self,
        content: str,
        name: str,
        metadata: dict[str, Any] | None = None,
        conversation_id: str | None = None,
        datapack_id: str | None = None,
        agent_id: str | None = None,
    ) -> str:
        def _replay() -> str:
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            artifact_id = f"art-{digest[:16]}"
            self._replay_artifacts[artifact_id] = {
                "id": artifact_id,
                "name": name,
                "content": content,
                "sha256": digest,
                "metadata": dict(metadata or {}),
            }
            return artifact_id

        content_type = "application/json" if name.lower().endswith(".json") else "text/plain"
        content_b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
        payload = await self._run_with_fallback(
            "artifact_put",
            {
                "content": content,
                "name": name,
                "filename": name,
                "content_base64": content_b64,
                "content_type": content_type,
                "metadata": metadata or {},
                "conversation_id": conversation_id,
                "datapack_id": self._datapack_map.get(datapack_id, datapack_id) if datapack_id else None,
                "agent_id": agent_id,
            },
            _replay,
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict):
            aid = payload.get("content_hash") or payload.get("artifact_id") or payload.get("id")
            if isinstance(aid, str) and aid:
                return aid
        return _replay()

    async def track_token_usage(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str,
    ) -> None:
        """Cloud-only token telemetry; no-op in local and replay modes."""
        mode = self._effective_mode()
        if mode != "cloud":
            return

        def _noop() -> None:
            return None

        await self._run_with_fallback(
            "track_token_usage",
            {
                "input_tokens": int(input_tokens),
                "output_tokens": int(output_tokens),
                "model": model,
            },
            _noop,
        )

    async def datapack_list(
        self,
        conversation_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        def _replay() -> list[dict[str, Any]]:
            return [{"name": agent.datapack, "id": agent.datapack} for agent in self.load_seed().agents]

        payload = await self._run_with_fallback(
            "datapack_list",
            {"conversation_id": conversation_id, "limit": limit},
            _replay,
        )
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict) and isinstance(payload.get("datapacks"), list):
            return [item for item in payload["datapacks"] if isinstance(item, dict)]
        return _extract_items(payload)

    async def datapack_create(
        self,
        name: str,
        description: str,
        conversation_id: str | None = None,
    ) -> str:
        def _replay() -> str:
            return name

        payload = await self._run_with_fallback(
            "datapack_create",
            {"name": name, "description": description, "conversation_id": conversation_id},
            _replay,
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict):
            did = payload.get("datapack_id") or payload.get("id")
            if isinstance(did, str) and did:
                return did
        return _replay()

    async def memory_get_by_id(
        self,
        memory_id: str,
        conversation_id: str | None = None,
        agent_id: str | None = None,
        datapack_id: str | None = None,
    ) -> dict[str, Any] | None:
        def _replay() -> dict[str, Any] | None:
            for mem in self._ensure_replay_memories():
                if mem.get("id") == memory_id:
                    return mem
            return None

        payload = await self._run_with_fallback(
            "memory_get_by_id",
            {
                "memory_id": memory_id,
                "id": memory_id,
                "conversation_id": conversation_id,
                "agent_id": agent_id,
                "datapack_id": self._datapack_map.get(datapack_id, datapack_id) if datapack_id else None,
            },
            _replay,
        )
        return payload if isinstance(payload, dict) else None

    async def knowledgebase_search(
        self,
        query: str,
        datapack: str,
        limit: int = 5,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        def _replay() -> list[dict[str, Any]]:
            q = query.lower()
            return [
                mem
                for mem in self._ensure_replay_memories()
                if mem.get("datapack") == datapack and (not q or any(tok in mem.get("text", "").lower() for tok in q.split()))
            ][:limit]

        payload = await self._run_with_fallback(
            "knowledgebase_search",
            {
                "query": query,
                "datapack_id": self._datapack_map.get(datapack, datapack),
                "limit": limit,
                "conversation_id": conversation_id,
            },
            _replay,
        )
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)][:limit]
        return _extract_items(payload)[:limit]
