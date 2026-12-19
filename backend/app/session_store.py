"""Per-visitor session store and proxy state isolation (rc-3 Design Lock)."""

from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any

from app.fides_canary import scan_canaries
from app.meko_client import MekoClient
from app.schemas import GENESIS_SHA256, DecisionTrace, compute_receipt_sha256

MAX_SESSIONS = 200
SESSION_TTL_SECONDS = 3600.0


class ImmuneProxyState:
    """In-memory proxy governance state (per visitor session or default shared state)."""

    def __init__(self) -> None:
        self.deny_ids: set[str] = set()
        self.revoked_antibodies: set[str] = set()
        self.antibodies: dict[str, dict[str, Any]] = {}
        self.source_classes: dict[str, str] = {}  # memory id -> class recorded at memory_add
        self.memory_datapacks: dict[str, str] = {}  # memory id -> datapack recorded at memory_add

    def reset(self) -> None:
        self.deny_ids.clear()
        self.source_classes.clear()
        self.memory_datapacks.clear()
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


class RuntimeImmuneStore:
    """Per-session immune store synced lazily from seed/demo-data.json."""

    def __init__(self, proxy_state: ImmuneProxyState) -> None:
        self.proxy_state = proxy_state
        self.decisions: list[DecisionTrace] = []
        self.memories: list[dict[str, Any]] = []
        self.quarantine_log: dict[str, dict[str, Any]] = {}
        self.initialized = False

    def ensure_loaded(self) -> None:
        if self.initialized:
            return
        client = MekoClient()
        seed = client.load_seed()
        self.decisions = [d.model_copy(deep=True) for d in seed.decisions]
        self.memories = [m.model_dump(mode="json", by_alias=True) for m in seed.memories]
        for d in self.decisions:
            if d.quarantine is not None:
                self.proxy_state.deny_ids.add(d.quarantine.memory_id)
            if d.antibody is not None and d.antibody.promoted_at:
                ab_dict = d.antibody.model_dump(mode="json", by_alias=True)
                ab_dict["datapack"] = "dp-eu-vendor-intake"
                self.proxy_state.antibodies[d.antibody.id] = ab_dict
                if d.antibody.revoked:
                    self.proxy_state.revoked_antibodies.add(d.antibody.id)
        self.initialized = True

    def reset(self) -> None:
        self.decisions = []
        self.memories = []
        self.quarantine_log = {}
        self.initialized = False
        self.proxy_state.reset()

    def get_decision(self, decision_no: int) -> tuple[int, DecisionTrace] | tuple[None, None]:
        self.ensure_loaded()
        for idx, dec in enumerate(self.decisions):
            if dec.decision_no == decision_no:
                return idx, dec
        return None, None

    def recompute_receipts(self) -> None:
        prev_sha = GENESIS_SHA256
        updated: list[DecisionTrace] = []
        for dec in self.decisions:
            new_sha = compute_receipt_sha256(prev_sha, dec)
            new_receipt = dec.receipt.model_copy(
                update={"sha256": new_sha, "prev_sha256": prev_sha, "verified": True}
            )
            updated.append(dec.model_copy(update={"receipt": new_receipt}))
            prev_sha = new_sha
        self.decisions = updated


class SessionState:
    """Isolated runtime immune + proxy governance state for one visitor session."""

    def __init__(self) -> None:
        self.proxy_state = ImmuneProxyState()
        self.store = RuntimeImmuneStore(self.proxy_state)
        self.last_access = time.monotonic()

    def reset(self) -> None:
        self.store.reset()
        self.last_access = time.monotonic()


def normalize_session_id(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    return cleaned[:128]


class SessionManager:
    """In-memory LRU + TTL map of visitor sessions, plus shared default when header is omitted."""

    def __init__(self, max_sessions: int = MAX_SESSIONS, ttl_seconds: float = SESSION_TTL_SECONDS) -> None:
        self.max_sessions = max_sessions
        self.ttl_seconds = ttl_seconds
        self.default = SessionState()
        self._sessions: OrderedDict[str, SessionState] = OrderedDict()

    def _evict_expired(self, now: float) -> None:
        expired = [sid for sid, st in self._sessions.items() if (now - st.last_access) > self.ttl_seconds]
        for sid in expired:
            self._sessions.pop(sid, None)

    def get(self, session_id: str | None = None) -> SessionState:
        sid = normalize_session_id(session_id)
        if sid is None:
            self.default.last_access = time.monotonic()
            return self.default

        now = time.monotonic()
        self._evict_expired(now)
        existing = self._sessions.get(sid)
        if existing is not None:
            existing.last_access = now
            self._sessions.move_to_end(sid)
            return existing

        while len(self._sessions) >= self.max_sessions:
            self._sessions.popitem(last=False)

        created = SessionState()
        created.last_access = now
        self._sessions[sid] = created
        return created

    def reset(self, session_id: str | None = None) -> SessionState:
        sid = normalize_session_id(session_id)
        if sid is None:
            self.default.reset()
            return self.default
        self._sessions.pop(sid, None)
        return self.get(sid)

    def active_count(self) -> int:
        self._evict_expired(time.monotonic())
        return len(self._sessions)


session_manager = SessionManager()
