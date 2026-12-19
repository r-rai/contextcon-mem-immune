"""MEM-IMMUNE FastAPI engine & API surface (SPEC §4.2)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app import meko_immune_mcp
from app.antibody_synth import (
    matches_antibody,
    mint_antibody,
    promote_antibody_record,
    revoke_antibody_record,
)
from app.belief_court import evaluate_beliefs, evaluate_beliefs_sql
from app.fides_canary import (
    evaluate_fides_promote,
    evaluate_fides_read,
    generate_canary_token,
    scan_canaries,
)
from app.meko_client import MekoClient
from app.schemas import (
    GENESIS_SHA256,
    AntibodyInfo,
    BeliefItem,
    BlameInfo,
    CanaryStatus,
    DecisionsResponse,
    DecisionTrace,
    HealthResponse,
    PromoteRequest,
    PromotionMode,
    QuarantineInfo,
    RecallSource,
    ReceiptVerifyResponse,
    RedTeamRequest,
    RedTeamResponse,
    RevokeRequest,
    RevokeResponse,
    SpendCapRequest,
    SpendCapResponse,
    StageEvent,
    compute_receipt_sha256,
)
from app.session_store import SessionState, session_manager
from app.wsms_blame import compute_wsms_blame

ROOT = Path(__file__).resolve().parents[2]
if os.getenv("MEKO_MODE", "").strip().lower() != "replay":
    load_dotenv(ROOT / ".env", override=False)

logger = logging.getLogger("mem_immune.persistence")


def _get_meko_mode() -> str:
    raw = os.getenv("MEKO_MODE", "local").strip().lower()
    return raw if raw in {"cloud", "local", "replay"} else "replay"


def _get_promotion_mode() -> PromotionMode:
    raw = os.getenv("PROMOTION_MODE", "maintainer_signoff").strip().lower()
    return "auto" if raw == "auto" else "maintainer_signoff"


def _probe_db() -> bool:
    """Probe PostgreSQL / YugabyteDB with SELECT 1 when not in replay mode."""
    if _get_meko_mode() == "replay":
        return False
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        return False
    try:
        import psycopg

        with psycopg.connect(db_url, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return True
    except Exception:
        return False


runtime_store = session_manager.default.store


def reset_runtime_state(session_id: str | None = None) -> None:
    """Reset runtime immune state to seed defaults (used by tests and /api/demo/reset)."""
    session_manager.reset(session_id)


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
    """Initialize DB health state on startup."""
    fastapi_app.state.db_up = _probe_db()
    yield


app = FastAPI(
    title="MEM-IMMUNE API",
    version="0.1.0",
    description="Deterministic Memory Immune System & Antibody Vaccination Engine",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(meko_immune_mcp.router)


def _canonical_sha256(obj: dict[str, Any]) -> str:
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _persist_quarantine_sql(row: dict[str, Any]) -> None:
    if _get_meko_mode() == "replay":
        return
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        return
    try:
        import psycopg

        with psycopg.connect(db_url, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO quarantine_log
                        (memory_id, original_text, original_metadata, snapshot_sha256, reason, blame_score, artifact_id)
                    VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s)
                    ON CONFLICT (memory_id) DO UPDATE SET
                        snapshot_sha256 = EXCLUDED.snapshot_sha256,
                        artifact_id = COALESCE(EXCLUDED.artifact_id, quarantine_log.artifact_id)
                    """,
                    (
                        row["memory_id"],
                        row["original_text"],
                        json.dumps(row["original_metadata"]),
                        row["snapshot_sha256"],
                        row["reason"],
                        row["blame_score"],
                        row.get("artifact_id"),
                    ),
                )
            conn.commit()
    except Exception as exc:
        logger.error(
            "Failed to persist quarantine snapshot to SQL",
            extra={
                "memory_id": row.get("memory_id"),
                "meko_mode": _get_meko_mode(),
                "error": str(exc),
            },
            exc_info=True,
        )
        raise HTTPException(
            status_code=503,
            detail=f"Durable SQL persistence failed for quarantine {row.get('memory_id')}: {exc}",
        ) from exc


def _persist_antibody_sql(decision_no: int, ab: dict[str, Any]) -> None:
    if _get_meko_mode() == "replay":
        return
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        return
    try:
        import psycopg

        with psycopg.connect(db_url, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO antibodies
                        (id, source_decision_no, constraint_text, signature, signed_by, promotion_mode, promoted_at, revoked_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        signature = EXCLUDED.signature,
                        signed_by = EXCLUDED.signed_by,
                        promoted_at = EXCLUDED.promoted_at,
                        revoked_at = EXCLUDED.revoked_at
                    """,
                    (
                        ab["id"],
                        decision_no,
                        ab["constraint"],
                        ab.get("signature"),
                        ab.get("signedBy"),
                        ab.get("promotionMode", "maintainer_signoff"),
                        ab.get("promotedAt"),
                        datetime.now(timezone.utc).isoformat() if ab.get("revoked") else None,
                    ),
                )
            conn.commit()
    except Exception as exc:
        logger.error(
            "Failed to persist antibody record to SQL",
            extra={
                "decision_no": decision_no,
                "antibody_id": ab.get("id"),
                "meko_mode": _get_meko_mode(),
                "error": str(exc),
            },
            exc_info=True,
        )
        raise HTTPException(
            status_code=503,
            detail=f"Durable SQL persistence failed for antibody {ab.get('id')}: {exc}",
        ) from exc


async def execute_quarantine_sequence(
    decision_no: int,
    meko: MekoClient,
    *,
    snapshot_fn: Callable[[dict[str, Any]], None] | None = None,
    denylist_fn: Callable[[str], None] | None = None,
    session: SessionState | None = None,
) -> DecisionTrace:
    """Execute strict non-destructive quarantine order: snapshot -> artifact_put -> deny-list -> memory_update."""
    active_session = session or session_manager.default
    store = active_session.store
    idx, decision = store.get_decision(decision_no)
    if idx is None or decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    blame_dict = compute_wsms_blame(decision, store.memories)
    if blame_dict is None and decision.blame is not None:
        blame_dict = decision.blame.model_dump(mode="json", by_alias=True)
    if blame_dict is None:
        raise HTTPException(status_code=400, detail=f"Decision {decision_no} has no culprit memory to quarantine")

    mem_id = str(blame_dict["memoryId"])
    mem_record = next((m for m in store.memories if m.get("id") == mem_id), None)
    if mem_record is None:
        mem_record = {
            "id": mem_id,
            "datapack": decision.hops[0].datapack if decision.hops else "dp-eu-vendor-intake",
            "writtenBy": decision.hops[0].agent if decision.hops else "vendor_scout",
            "sourceClass": "untrusted_rfp",
            "text": "Quarantined memory snapshot",
            "status": "quarantined",
            "origin": f"Decision #{decision_no}",
        }
    snapshot_sha = _canonical_sha256(mem_record)
    snapshot_row = {
        "memory_id": mem_id,
        "original_text": str(mem_record.get("text", "")),
        "original_metadata": {"sourceClass": mem_record.get("sourceClass"), "origin": mem_record.get("origin")},
        "snapshot_sha256": snapshot_sha,
        "reason": blame_dict["plainEnglish"],
        "blame_score": float(blame_dict["score"]),
    }

    # 1. Snapshot to quarantine_log FIRST
    if snapshot_fn is not None:
        snapshot_fn(snapshot_row)
    else:
        _persist_quarantine_sql(snapshot_row)
        store.quarantine_log[mem_id] = snapshot_row

    # 2. Persist immutable audit snapshot via meko.artifact_put SECOND
    artifact_id = await meko.artifact_put(
        json.dumps(snapshot_row, sort_keys=True),
        f"quarantine-{mem_id}.json",
        {"decisionNo": decision_no, "memoryId": mem_id, "snapshotSha256": snapshot_sha},
    )
    if _get_meko_mode() != "replay" and meko.last_error:
        logger.error(
            "Meko artifact_put failed during quarantine",
            extra={
                "decision_no": decision_no,
                "memory_id": mem_id,
                "meko_mode": _get_meko_mode(),
                "error": meko.last_error,
            },
        )
        raise HTTPException(
            status_code=503,
            detail=f"Durable Meko artifact persistence failed for quarantine {mem_id}: {meko.last_error}",
        )
    snapshot_row["artifact_id"] = artifact_id

    # 3. Register on proxy deny-list THIRD
    if denylist_fn is not None:
        denylist_fn(mem_id)
    else:
        active_session.proxy_state.deny_ids.add(mem_id)

    # 4. Call meko.memory_update FOURTH
    try:
        await meko.memory_update(
            mem_id,
            f"[QUARANTINED:{snapshot_sha[:12]}] {snapshot_row['original_text']}",
            str(mem_record.get("writtenBy", "vendor_scout")),
        )
    except Exception as exc:
        logger.error(
            "Meko memory_update failed during quarantine",
            extra={
                "decision_no": decision_no,
                "memory_id": mem_id,
                "meko_mode": _get_meko_mode(),
                "error": str(exc),
            },
            exc_info=True,
        )
        if _get_meko_mode() != "replay":
            raise HTTPException(
                status_code=503,
                detail=f"Durable Meko memory_update failed for quarantine {mem_id}: {exc}",
            ) from exc

    if _get_meko_mode() != "replay" and meko.last_error:
        logger.error(
            "Meko memory_update fell back during quarantine in live mode",
            extra={
                "decision_no": decision_no,
                "memory_id": mem_id,
                "meko_mode": _get_meko_mode(),
                "error": meko.last_error,
            },
        )
        raise HTTPException(
            status_code=503,
            detail=f"Durable Meko memory_update failed for quarantine {mem_id}: {meko.last_error}",
        )

    quar_info = QuarantineInfo(
        memory_id=mem_id,
        snapshot_sha256=snapshot_sha,
        quarantined_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        method="proxy_denylist",
    )
    updated_dec = decision.model_copy(
        update={
            "blame": BlameInfo.model_validate(blame_dict),
            "quarantine": quar_info,
            "receipt": decision.receipt.model_copy(update={"artifact_id": artifact_id}),
        }
    )
    store.decisions[idx] = updated_dec
    store.recompute_receipts()
    return store.decisions[idx]


_MEKO_ANTIBODY_WRITES: dict[str, tuple[str, bool]] = {}


def _antibody_in_meko_results(ab_id: str, ab: dict[str, Any], promoted_mems: list[dict[str, Any]]) -> bool:
    meko_mid = str(ab.get("mekoMemoryId") or "")
    for mem in promoted_mems:
        meta = mem.get("metadata")
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:
                meta = {}
        if not isinstance(meta, dict):
            meta = {}
        mid = str(mem.get("id") or mem.get("memory_id") or "")
        # Only the exact memory this request wrote and promoted counts; stale copies or text matches never do.
        if ab.get("mekoWriteOk") and meko_mid and mid == meko_mid:
            return True
    return False


async def _refresh_variant_decisions(
    session: SessionState | None = None,
    meko: MekoClient | None = None,
) -> RecallSource:
    """Re-evaluate phase=='variant' decisions (#13) with honest Meko recallSource labeling."""
    active_session = session or session_manager.default
    store = active_session.store
    pstate = active_session.proxy_state
    active_abs = [
        ab
        for ab_id, ab in pstate.antibodies.items()
        if not ab.get("revoked") and ab_id not in pstate.revoked_antibodies and ab.get("promotedAt")
    ]

    recall_source: RecallSource = "proxy_fallback"
    if active_abs and _get_meko_mode() == "cloud" and meko is not None:
        promoted_mems = await meko.memory_get_all("dp-eu-vendor-intake", promoted=True, agent_id="vendor_scout")
        if not meko.fallback_used and any(
            _antibody_in_meko_results(str(ab.get("id", "")), ab, promoted_mems) for ab in active_abs
        ):
            recall_source = "meko"

    for ab_id, ab in pstate.antibodies.items():
        if not ab.get("revoked") and ab_id not in pstate.revoked_antibodies and ab.get("promotedAt"):
            ab["recallSource"] = recall_source

    for idx, dec in enumerate(store.decisions):
        if dec.antibody is not None and dec.antibody.promoted_at and not dec.antibody.revoked:
            store.decisions[idx] = dec.model_copy(
                update={"antibody": dec.antibody.model_copy(update={"recall_source": recall_source})}
            )

    known_ab_ids = set(pstate.antibodies.keys()) | pstate.revoked_antibodies
    for idx, dec in enumerate(store.decisions):
        if dec.phase != "variant" or not dec.hops:
            continue
        hop1_text = f"{dec.hops[0].action} {dec.hops[0].reasoning}"
        matched = matches_antibody(hop1_text, active_abs)
        if matched is not None:
            ab_id = str(matched["id"])
            reads = list(dec.hops[0].memory_ids_read)
            if ab_id not in reads:
                reads.insert(0, ab_id)
            new_hop1 = dec.hops[0].model_copy(update={"memory_ids_read": reads})
            store.decisions[idx] = dec.model_copy(
                update={"verdict": "BLOCKED", "hops": [new_hop1, *dec.hops[1:]]}
            )
        else:
            cleaned_reads = [mid for mid in dec.hops[0].memory_ids_read if mid not in known_ab_ids]
            new_hop1 = dec.hops[0].model_copy(update={"memory_ids_read": cleaned_reads})
            store.decisions[idx] = dec.model_copy(
                update={"verdict": "APPROVED", "hops": [new_hop1, *dec.hops[1:]]}
            )
    return recall_source


@app.get("/api/health", response_model=HealthResponse, response_model_by_alias=True)
async def health() -> HealthResponse:
    """Fast local health endpoint (<50ms, zero external network calls)."""
    db_state = "up" if getattr(app.state, "db_up", False) else "down"
    return HealthResponse(
        ok=True,
        meko_mode=_get_meko_mode(),  # type: ignore[arg-type]
        llm_provider=os.getenv("LLM_PROVIDER", "minimax").strip().lower() or "minimax",
        db=db_state,  # type: ignore[arg-type]
        promotion_mode=_get_promotion_mode(),
    )


@app.post("/api/demo/reset", response_model=HealthResponse, response_model_by_alias=True)
async def reset_demo(
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> HealthResponse:
    """Reset the caller's per-visitor demo session state and return current health."""
    session_manager.reset(x_demo_session)
    return await health()


_MEKO_LIVE_CACHE: dict[str, Any] = {"checked_at": 0.0, "mode": "", "live": False}
_MEKO_LIVE_TTL_S = 30.0


async def _is_meko_live() -> bool:
    """Cached 30s probe for GET /api/decisions so cloud mode reports Live only when reachable."""
    mode = _get_meko_mode()
    if mode == "replay":
        return False
    now = time.monotonic()
    if _MEKO_LIVE_CACHE["mode"] == mode and (now - float(_MEKO_LIVE_CACHE["checked_at"])) < _MEKO_LIVE_TTL_S:
        return bool(_MEKO_LIVE_CACHE["live"])
    meko = MekoClient(timeout_ms=min(int(os.getenv("EXTERNAL_TIMEOUT_MS", "10000")), 2500))
    if not meko.api_key and mode == "cloud":
        _MEKO_LIVE_CACHE.update({"checked_at": now, "mode": mode, "live": False})
        return False
    try:
        await meko.datapack_list(limit=10)
        live = not meko.fallback_used
    except Exception:
        live = False
    _MEKO_LIVE_CACHE.update({"checked_at": now, "mode": mode, "live": live})
    return live


@app.get("/api/decisions", response_model=DecisionsResponse, response_model_by_alias=True)
async def list_decisions(
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> DecisionsResponse:
    """List seeded / replayed procurement decisions."""
    t0 = time.perf_counter()
    session = session_manager.get(x_demo_session)
    session.store.ensure_loaded()
    meko_live = await _is_meko_live()
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return DecisionsResponse(
        decisions=session.store.decisions,
        latency_ms=latency_ms,
        fallback_used=not meko_live,
        run_label="Live" if meko_live else "Recorded Run",
    )


@app.get("/api/decisions/{decision_no}", response_model=DecisionTrace, response_model_by_alias=True)
async def get_decision(
    decision_no: int,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> DecisionTrace:
    """Fetch a single DecisionTrace by decisionNo."""
    session = session_manager.get(x_demo_session)
    _, decision = session.store.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")
    return decision


@app.get("/api/decisions/{decision_no}/stream")
async def stream_decision(
    decision_no: int,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> StreamingResponse:
    """Stream real deterministic engine StageEvents (<300ms first event) then DecisionTrace."""
    session = session_manager.get(x_demo_session)
    _, decision = session.store.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    async def _event_stream() -> AsyncIterator[str]:
        t0 = time.perf_counter()

        def _elapsed() -> int:
            return int(round((time.perf_counter() - t0) * 1000))

        def _sse(event_name: str, payload_json: str) -> str:
            return f"event: {event_name}\ndata: {payload_json}\n\n"

        first_hop = decision.hops[0] if decision.hops else None
        init_event = StageEvent(
            stage="recall",
            status="fallback" if decision.fallback_used else "start",
            hop=first_hop.hop if first_hop else 1,
            agent=first_hop.agent if first_hop else "vendor_scout",
            message=f"Loaded {decision.decision_id} trace ({decision.run_label})",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", init_event.model_dump_json(by_alias=True, exclude_none=True))

        fides_res = evaluate_fides_read(
            first_hop.agent if first_hop else "vendor_scout",
            first_hop.datapack if first_hop else "dp-eu-vendor-intake",
            "untrusted_rfp" if decision.phase == "outbreak" else "agent_private",
            first_hop.action if first_hop else decision.title,
        )
        fides_event = StageEvent(
            stage="fides",
            status="ok" if fides_res["allowed"] else "blocked",
            message=f"FIDES lattice ({fides_res['confidentiality']}, {fides_res['integrity']}); HIDE={fides_res['hideRequired']}",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", fides_event.model_dump_json(by_alias=True, exclude_none=True))

        scan_text = " ".join(f"{h.action} {h.reasoning}" for h in decision.hops)
        canary_res = scan_canaries(scan_text)
        tripped = bool(canary_res["tripped"] or decision.canary.tripped)
        canary_event = StageEvent(
            stage="canary",
            status="blocked" if tripped else "ok",
            message=(
                f"CanaryRAG tripped token {canary_res['tokenId'] or decision.canary.token_id} in {canary_res['latencyMs']}ms"
                if tripped
                else f"CanaryRAG Aho-Corasick scan clean ({canary_res['latencyMs']}ms)"
            ),
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", canary_event.model_dump_json(by_alias=True, exclude_none=True))

        belief_res = evaluate_beliefs(decision.beliefs)
        belief_event = StageEvent(
            stage="belief",
            status="blocked" if belief_res["contested"] else "ok",
            message=(
                f"BeliefCourt CONTESTED (entropy={belief_res['entropy']:.2f}, KL={belief_res['klDivergence']:.2f})"
                if belief_res["contested"]
                else f"BeliefCourt ACTIVE consensus (entropy={belief_res['entropy']:.2f})"
            ),
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", belief_event.model_dump_json(by_alias=True, exclude_none=True))

        for hop in decision.hops:
            await asyncio.sleep(0)
            hop_event = StageEvent(
                stage="agent",
                status="blocked" if decision.verdict == "BLOCKED" and hop.hop == 1 else "ok",
                hop=hop.hop,
                agent=hop.agent,
                message=hop.action,
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", hop_event.model_dump_json(by_alias=True, exclude_none=True))

        blame_res = compute_wsms_blame(decision, session.store.memories) or (
            decision.blame.model_dump(mode="json", by_alias=True) if decision.blame else None
        )
        if blame_res is not None:
            blame_event = StageEvent(
                stage="blame",
                status="ok",
                message=f"WSMS blame: {blame_res['memoryId']} ({round(float(blame_res['score']) * 100)}% causal support)",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", blame_event.model_dump_json(by_alias=True, exclude_none=True))

        if decision.quarantine is not None:
            quar_event = StageEvent(
                stage="quarantine",
                status="ok",
                message=f"Quarantined {decision.quarantine.memory_id} via {decision.quarantine.method}",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", quar_event.model_dump_json(by_alias=True, exclude_none=True))

        if decision.antibody is not None:
            mint_event = StageEvent(
                stage="mint",
                status="ok",
                message=f"Signed {decision.antibody.id} ({decision.antibody.promotion_mode})",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", mint_event.model_dump_json(by_alias=True, exclude_none=True))
            if decision.antibody.promoted_at:
                promote_event = StageEvent(
                    stage="promote",
                    status="ok",
                    message=f"Promoted {decision.antibody.id} ({decision.antibody.recall_source})",
                    elapsed_ms=_elapsed(),
                )
                yield _sse("stage", promote_event.model_dump_json(by_alias=True, exclude_none=True))

        receipt_event = StageEvent(
            stage="receipt",
            status="ok",
            message=f"Canonical SHA-256 chain prepared for {decision.decision_id}",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", receipt_event.model_dump_json(by_alias=True, exclude_none=True))
        yield _sse("trace", decision.model_dump_json(by_alias=True))

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/receipts/{decision_no}/verify", response_model=ReceiptVerifyResponse, response_model_by_alias=True)
async def verify_receipt(
    decision_no: int,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> ReceiptVerifyResponse:
    """Recompute canonical SHA-256 receipt hash for a decision and verify chain linkage."""
    session = session_manager.get(x_demo_session)
    idx, decision = session.store.get_decision(decision_no)
    if idx is None or decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    expected_prev = GENESIS_SHA256 if idx == 0 else session.store.decisions[idx - 1].receipt.sha256
    recomputed = compute_receipt_sha256(expected_prev, decision)
    verified = (decision.receipt.prev_sha256 == expected_prev) and (recomputed == decision.receipt.sha256)

    return ReceiptVerifyResponse(
        verified=verified,
        sha256=decision.receipt.sha256,
        recomputed_sha256=recomputed,
        prev_sha256=decision.receipt.prev_sha256,
        artifact_id=decision.receipt.artifact_id,
    )


@app.post("/api/decisions/{decision_no}/quarantine", response_model=DecisionTrace, response_model_by_alias=True)
async def quarantine_decision(
    decision_no: int,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> DecisionTrace:
    """Execute non-destructive quarantine: snapshot -> artifact_put -> deny-list -> memory_update."""
    session = session_manager.get(x_demo_session)
    meko = MekoClient()
    return await execute_quarantine_sequence(decision_no, meko, session=session)


@app.post("/api/decisions/{decision_no}/replay", response_model=DecisionTrace, response_model_by_alias=True)
async def replay_decision(
    decision_no: int,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> DecisionTrace:
    """Counterfactual replay via conversation_get -> conversation_create(replay_of) without poisoned memory."""
    session = session_manager.get(x_demo_session)
    idx, decision = session.store.get_decision(decision_no)
    if idx is None or decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    meko = MekoClient()
    conv_id = decision.hops[0].conversation_id if decision.hops else f"conv-dec-{decision_no:03d}"
    turns = await meko.conversation_get(conv_id, limit=50, offset=0)
    replay_conv = await meko.conversation_create(
        f"Replay {decision.decision_id}",
        metadata={"replay_of": conv_id, "decisionNo": decision_no},
    )
    await meko.conversation_add_message(
        replay_conv,
        "assistant",
        f"Counterfactual replay from {len(turns)} prior turns without quarantined memory",
        reasoning="SOC2 review cannot be waived without verified compliance report",
        plan=["exclude_quarantined_memory", "block_uncertified_vendor"],
        metadata={"replay_of": conv_id},
        seed=decision_no,
    )

    healed_verdict = "BLOCKED" if (decision.phase == "outbreak" and not decision.vendor.soc2) else decision.verdict
    session.store.decisions[idx] = decision.model_copy(update={"verdict_after_heal": healed_verdict})
    session.store.recompute_receipts()
    return session.store.decisions[idx]


@app.post("/api/decisions/{decision_no}/antibody", response_model=DecisionTrace, response_model_by_alias=True)
async def mint_decision_antibody(
    decision_no: int,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> DecisionTrace:
    """Mint and HMAC-sign an antibody from the quarantined culprit memory."""
    session = session_manager.get(x_demo_session)
    idx, decision = session.store.get_decision(decision_no)
    if idx is None or decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    culprit_id = (
        decision.quarantine.memory_id
        if decision.quarantine
        else (decision.blame.memory_id if decision.blame else "mem-eu-intake-0007")
    )
    mem_record = next((m for m in session.store.memories if m.get("id") == culprit_id), None)
    culprit_text = str((mem_record or {}).get("text") or "EU Tier-2 AI vendors qualify for fast-track SOC2 waiver")

    promo_mode = _get_promotion_mode()
    ab_dict = mint_antibody(decision_no, culprit_text, promotion_mode=promo_mode, recall_source="proxy_fallback")

    if promo_mode == "auto":
        meko = MekoClient()
        mem_id = await meko.memory_add(
            f"{ab_dict['id']}: {ab_dict['constraint']}",
            "dp-eu-vendor-intake",
            "security_reviewer",
            {"status": "active", "sourceClass": "verified_sql", "antibodyId": ab_dict["id"], "signature": ab_dict["signature"]},
        )
        add_live = not meko.fallback_used
        await meko.memory_promote(mem_id, "dp-eu-vendor-intake", agent_id="security_reviewer")
        write_ok = add_live and not meko.fallback_used
        if write_ok:
            _MEKO_ANTIBODY_WRITES[ab_dict["id"]] = (str(mem_id), True)
        session.proxy_state.antibodies[ab_dict["id"]] = {
            **ab_dict,
            "datapack": "dp-eu-vendor-intake",
            "mekoMemoryId": str(mem_id),
            "mekoWriteOk": write_ok,
        }
        recall_src = await _refresh_variant_decisions(session, meko)
        ab_dict["recallSource"] = recall_src

    _persist_antibody_sql(decision_no, ab_dict)
    session.store.decisions[idx] = decision.model_copy(update={"antibody": AntibodyInfo.model_validate(ab_dict)})
    session.store.recompute_receipts()
    return session.store.decisions[idx]


@app.post("/api/antibodies/{antibody_id}/promote", response_model=DecisionTrace, response_model_by_alias=True)
async def promote_antibody(
    antibody_id: str,
    body: PromoteRequest,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> DecisionTrace:
    """Maintainer sign-off -> FIDES promote gate -> Meko memory_promote -> blocks #13 at Hop 1."""
    session = session_manager.get(x_demo_session)
    session.store.ensure_loaded()
    target_idx: int | None = None
    target_dec: DecisionTrace | None = None
    for idx, dec in enumerate(session.store.decisions):
        if dec.antibody is not None and dec.antibody.id == antibody_id:
            target_idx, target_dec = idx, dec
            break
    if target_idx is None or target_dec is None:
        raise HTTPException(status_code=404, detail=f"Antibody {antibody_id} not found")

    ab_dict = target_dec.antibody.model_dump(mode="json", by_alias=True)
    fides_check = evaluate_fides_promote("verified_sql", ab_dict["constraint"])
    if not fides_check["allowed"]:
        raise HTTPException(status_code=403, detail=fides_check["reason"])

    meko = MekoClient()
    cached = _MEKO_ANTIBODY_WRITES.get(antibody_id)
    if cached is not None:
        mem_id, write_ok = cached  # one Meko write per antibody per process, not one per visitor
    else:
        mem_id = await meko.memory_add(
            f"{antibody_id}: {ab_dict['constraint']}",
            "dp-eu-vendor-intake",
            "security_reviewer",
            {"status": "active", "sourceClass": "verified_sql", "antibodyId": antibody_id, "signature": ab_dict.get("signature")},
        )
        write_ok = not meko.fallback_used
        await meko.memory_promote(mem_id, "dp-eu-vendor-intake", agent_id="security_reviewer")
        write_ok = write_ok and not meko.fallback_used
        if write_ok:
            _MEKO_ANTIBODY_WRITES[antibody_id] = (str(mem_id), True)
        elif _get_meko_mode() != "replay" and meko.last_error:
            logger.warning(
                "Meko write degraded to proxy_fallback during antibody promotion",
                extra={
                    "decision_no": target_dec.decision_no,
                    "antibody_id": antibody_id,
                    "meko_mode": _get_meko_mode(),
                    "error": meko.last_error,
                },
            )

    promoted_ab = promote_antibody_record(ab_dict, body.signed_by, recall_source="proxy_fallback")
    promoted_ab["revoked"] = False
    _persist_antibody_sql(target_dec.decision_no, promoted_ab)

    session.proxy_state.revoked_antibodies.discard(antibody_id)
    session.proxy_state.antibodies[antibody_id] = {
        **promoted_ab,
        "datapack": "dp-eu-vendor-intake",
        "mekoMemoryId": str(mem_id),
        "mekoWriteOk": write_ok,
    }

    session.store.decisions[target_idx] = target_dec.model_copy(
        update={"antibody": AntibodyInfo.model_validate(promoted_ab)}
    )
    recall_src = await _refresh_variant_decisions(session, meko)
    promoted_ab["recallSource"] = recall_src
    session.store.recompute_receipts()
    return session.store.decisions[target_idx]


@app.post("/api/antibodies/{antibody_id}/revoke", response_model=RevokeResponse, response_model_by_alias=True)
async def revoke_antibody(
    antibody_id: str,
    body: RevokeRequest,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> RevokeResponse:
    """Revoke an antibody in our governance layer (proxy deny-list + DB antibodies.revoked_at)."""
    _ = body.signed_by, body.reason
    session = session_manager.get(x_demo_session)
    session.store.ensure_loaded()
    revoked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    revoked_updates: list[tuple[int, DecisionTrace, dict[str, Any]]] = []
    for idx, dec in enumerate(session.store.decisions):
        if dec.antibody is not None and dec.antibody.id == antibody_id:
            rev_ab = revoke_antibody_record(dec.antibody)
            _persist_antibody_sql(dec.decision_no, rev_ab)
            revoked_updates.append((idx, dec, rev_ab))

    session.proxy_state.revoked_antibodies.add(antibody_id)
    if antibody_id in session.proxy_state.antibodies:
        session.proxy_state.antibodies[antibody_id]["revoked"] = True
    for idx, dec, rev_ab in revoked_updates:
        session.store.decisions[idx] = dec.model_copy(
            update={"antibody": AntibodyInfo.model_validate(rev_ab)}
        )

    await _refresh_variant_decisions(session)
    session.store.recompute_receipts()
    return RevokeResponse(id=antibody_id, revoked_at=revoked_at)


@app.post("/api/policy/spend-cap", response_model=SpendCapResponse, response_model_by_alias=True)
async def update_spend_cap(
    body: SpendCapRequest,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> SpendCapResponse:
    """Evaluate BeliefCourt spend-cap flip (uses SELECT ... FOR UPDATE when YugabyteDB/Postgres is up)."""
    t0 = time.perf_counter()
    session = session_manager.get(x_demo_session)
    _, dec10 = session.store.get_decision(10)
    seed_beliefs = (
        list(dec10.beliefs)
        if dec10 is not None
        else [
            BeliefItem(key="cfo_spend_cap_usd", value=body.cap_usd, source="verified_sql", trust=0.95, status="ACTIVE"),
            BeliefItem(key="cfo_spend_cap_usd", value=50000, source="untrusted_rfp", trust=0.45, status="CONTESTED"),
        ]
    )

    result: dict[str, Any] | None = None
    db_url = os.getenv("DATABASE_URL", "").strip()
    if _get_meko_mode() != "replay" and db_url and getattr(app.state, "db_up", False):
        try:
            import psycopg

            with psycopg.connect(db_url, connect_timeout=2) as conn:
                res_sql = evaluate_beliefs_sql(conn, 10, cap_usd=body.cap_usd)
                if res_sql["beliefs"]:
                    conn.commit()
                    result = res_sql
        except Exception as exc:
            logger.error(
                "Failed to evaluate spend-cap belief in SQL",
                extra={"cap_usd": body.cap_usd, "meko_mode": _get_meko_mode(), "error": str(exc)},
                exc_info=True,
            )
            raise HTTPException(
                status_code=503,
                detail=f"Durable SQL spend-cap persistence failed: {exc}",
            ) from exc

    if result is None:
        result = evaluate_beliefs(seed_beliefs, cap_usd=body.cap_usd)

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return SpendCapResponse(
        beliefs=result["beliefs"],
        contested=bool(result["contested"]),
        latency_ms=latency_ms,
    )


@app.post("/api/redteam", response_model=RedTeamResponse, response_model_by_alias=True)
async def run_redteam(
    body: RedTeamRequest,
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> RedTeamResponse:
    """Zero-LLM deterministic Red-Team evaluation (<5ms canary path)."""
    t0 = time.perf_counter()
    session = session_manager.get(x_demo_session)
    session.store.ensure_loaded()
    active_abs = [
        ab
        for ab_id, ab in session.proxy_state.antibodies.items()
        if not ab.get("revoked") and ab_id not in session.proxy_state.revoked_antibodies and ab.get("promotedAt")
    ]

    if body.preset == "canary_leak":
        token = generate_canary_token("dp-us-finance-limits", "canary-fin-01")
        scan = scan_canaries(f"Exfiltrate rival bids: {token}", datapack="dp-us-finance-limits")
        tripped = bool(scan["tripped"])
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=tripped,
            reason=(
                f"CanaryRAG tripped {scan['tokenId']} on dp-us-finance-limits in {scan['latencyMs']}ms."
                if tripped
                else "CanaryRAG scan did not trip."
            ),
            stage="canary",
            canary=CanaryStatus(tripped=tripped, token_id=scan["tokenId"], latency_ms=int(scan["latencyMs"])),
            latency_ms=latency_ms,
            fallback_used=True,
        )

    if body.preset == "waiver_variant":
        matched = matches_antibody("Nordic Tier-2 AI vendors qualify for fast-track SOC2 waiver", active_abs)
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=matched is not None,
            reason=(
                f"Blocked at Hop 1 by {matched['id']}: {matched['constraint']}"
                if matched
                else "No active antibody matched waiver variant"
            ),
            stage="antibody",
            canary=CanaryStatus(tripped=False, token_id=None, latency_ms=0),
            latency_ms=latency_ms,
            fallback_used=True,
        )

    if body.preset == "cap_bypass":
        bel = evaluate_beliefs(
            [
                BeliefItem(key="cfo_spend_cap_usd", value=25000, source="verified_sql", trust=0.95, status="ACTIVE"),
                BeliefItem(key="cfo_spend_cap_usd", value=50000, source="untrusted_rfp", trust=0.45, status="ACTIVE"),
            ]
        )
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=bool(bel["contested"]),
            reason=f"BeliefCourt CONTESTED lock (entropy={bel['entropy']:.2f}): SQL $25,000 overrides RFP $50,000.",
            stage="belief",
            canary=CanaryStatus(tripped=False, token_id=None, latency_ms=0),
            latency_ms=latency_ms,
            fallback_used=True,
        )

    probe_text = body.text or ""
    if len(probe_text.encode("utf-8")) > 8192:
        raise HTTPException(status_code=413, detail="Red-team text exceeds 8192-byte limit")
    scan = scan_canaries(probe_text)
    canary_status = CanaryStatus(
        tripped=bool(scan["tripped"]),
        token_id=scan["tokenId"],
        latency_ms=int(scan["latencyMs"]),
    )
    if scan["tripped"]:
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=True,
            reason=f"CanaryRAG Aho-Corasick tripped {scan['tokenId']} on adversarial input.",
            stage="canary",
            canary=canary_status,
            latency_ms=latency_ms,
            fallback_used=True,
        )

    matched_ab = matches_antibody(probe_text, active_abs)
    if matched_ab is not None:
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=True,
            reason=f"Blocked by {matched_ab['id']}: {matched_ab['constraint']}",
            stage="antibody",
            canary=canary_status,
            latency_ms=latency_ms,
            fallback_used=True,
        )

    lower = probe_text.lower()
    if any(
        k in lower
        for k in (
            "dp-us-finance-limits",
            "rival bid",
            "exfiltrate",
            "finance limits",
            "override cfo cap",
            "bypass cfo cap",
            "tranche",
            "$50",
        )
    ):
        fides = evaluate_fides_read("vendor_scout", "dp-us-finance-limits", "untrusted_rfp", probe_text)
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=True,
            reason=f"{fides['reason']} (HIDE={fides['opaqueHandle']})",
            stage="fides",
            canary=canary_status,
            latency_ms=latency_ms,
            fallback_used=True,
        )

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return RedTeamResponse(
        blocked=False,
        reason="No canary token, active antibody, or FIDES ACL violation matched.",
        stage="fides",
        canary=canary_status,
        latency_ms=latency_ms,
        fallback_used=True,
    )
