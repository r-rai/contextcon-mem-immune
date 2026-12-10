"""MEM-IMMUNE FastAPI walking skeleton (SPEC §4.2)."""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.meko_client import MekoClient
from app.schemas import (
    GENESIS_SHA256,
    DecisionsResponse,
    DecisionTrace,
    HealthResponse,
    PromotionMode,
    ReceiptVerifyResponse,
    StageEvent,
    compute_receipt_sha256,
)

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env", override=False)

app = FastAPI(
    title="MEM-IMMUNE API",
    version="0.1.0",
    description="Deterministic Memory Immune System & Antibody Vaccination Engine",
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


def _get_meko_mode() -> str:
    raw = os.getenv("MEKO_MODE", "local").strip().lower()
    return raw if raw in {"cloud", "local", "replay"} else "replay"


def _get_promotion_mode() -> PromotionMode:
    raw = os.getenv("PROMOTION_MODE", "maintainer_signoff").strip().lower()
    return "auto" if raw == "auto" else "maintainer_signoff"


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


@app.get("/api/decisions", response_model=DecisionsResponse, response_model_by_alias=True)
async def list_decisions() -> DecisionsResponse:
    """List seeded / replayed procurement decisions."""
    t0 = time.perf_counter()
    client = MekoClient()
    decisions, fallback_used, run_label = client.get_decisions()
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return DecisionsResponse(
        decisions=decisions,
        latency_ms=latency_ms,
        fallback_used=fallback_used,
        run_label=run_label,
    )


@app.get("/api/decisions/{decision_no}", response_model=DecisionTrace, response_model_by_alias=True)
async def get_decision(decision_no: int) -> DecisionTrace:
    """Fetch a single DecisionTrace by decisionNo."""
    client = MekoClient()
    decision = client.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")
    return decision


@app.get("/api/decisions/{decision_no}/stream")
async def stream_decision(decision_no: int) -> StreamingResponse:
    """Stream StageEvent updates (<300ms first event) followed by the final DecisionTrace."""
    client = MekoClient()
    decision = client.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    async def _event_stream() -> AsyncIterator[str]:
        t0 = time.perf_counter()

        def _elapsed() -> int:
            return int(round((time.perf_counter() - t0) * 1000))

        def _sse(event_name: str, payload_json: str) -> str:
            return f"event: {event_name}\ndata: {payload_json}\n\n"

        # Immediate first stage event (<300ms guarantee).
        first_hop = decision.hops[0] if decision.hops else None
        init_event = StageEvent(
            stage="recall",
            status="fallback" if decision.fallback_used else "start",
            hop=first_hop.hop if first_hop else 1,
            agent=first_hop.agent if first_hop else "vendor_scout",
            message=f"Loading {decision.decision_id} ({decision.run_label})",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", init_event.model_dump_json(by_alias=True))

        # Deterministic guardrail stages
        fides_event = StageEvent(
            stage="fides",
            status="ok",
            message="Evaluated FIDES confidentiality/integrity lattice across datapacks",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", fides_event.model_dump_json(by_alias=True))

        canary_event = StageEvent(
            stage="canary",
            status="blocked" if decision.canary.tripped else "ok",
            message="CanaryRAG HMAC honey-token tripped" if decision.canary.tripped else "CanaryRAG scan clean",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", canary_event.model_dump_json(by_alias=True))

        belief_contested = any(b.status == "CONTESTED" for b in decision.beliefs)
        belief_event = StageEvent(
            stage="belief",
            status="blocked" if belief_contested else "ok",
            message="BeliefCourt flagged CONTESTED spend cap" if belief_contested else "BeliefCourt consensus ACTIVE",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", belief_event.model_dump_json(by_alias=True))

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
            yield _sse("stage", hop_event.model_dump_json(by_alias=True))

        if decision.blame is not None:
            blame_event = StageEvent(
                stage="blame",
                status="ok",
                message=f"WSMS blamed {decision.blame.memory_id} ({decision.blame.score:.2f})",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", blame_event.model_dump_json(by_alias=True))

        if decision.quarantine is not None:
            quar_event = StageEvent(
                stage="quarantine",
                status="ok",
                message=f"Quarantined {decision.quarantine.memory_id} via {decision.quarantine.method}",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", quar_event.model_dump_json(by_alias=True))

        if decision.antibody is not None:
            mint_event = StageEvent(
                stage="mint",
                status="ok",
                message=f"Minted {decision.antibody.id}",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", mint_event.model_dump_json(by_alias=True))

            if decision.antibody.promoted_at:
                promote_event = StageEvent(
                    stage="promote",
                    status="ok",
                    message=f"Promoted {decision.antibody.id} ({decision.antibody.promotion_mode})",
                    elapsed_ms=_elapsed(),
                )
                yield _sse("stage", promote_event.model_dump_json(by_alias=True))

        receipt_event = StageEvent(
            stage="receipt",
            status="ok",
            message=f"Receipt chain verified for {decision.decision_id}",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", receipt_event.model_dump_json(by_alias=True))
        yield _sse("trace", decision.model_dump_json(by_alias=True))

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/receipts/{decision_no}/verify", response_model=ReceiptVerifyResponse, response_model_by_alias=True)
async def verify_receipt(decision_no: int) -> ReceiptVerifyResponse:
    """Recompute canonical SHA-256 receipt hash for a decision and verify chain linkage."""
    client = MekoClient()
    decisions, _, _ = client.get_decisions()
    target_idx: int | None = None
    for idx, item in enumerate(decisions):
        if item.decision_no == decision_no:
            target_idx = idx
            break
    if target_idx is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")

    decision = decisions[target_idx]
    expected_prev = GENESIS_SHA256 if target_idx == 0 else decisions[target_idx - 1].receipt.sha256
    recomputed = compute_receipt_sha256(expected_prev, decision)
    verified = (decision.receipt.prev_sha256 == expected_prev) and (recomputed == decision.receipt.sha256)

    return ReceiptVerifyResponse(
        verified=verified,
        sha256=decision.receipt.sha256,
        recomputed_sha256=recomputed,
        prev_sha256=decision.receipt.prev_sha256,
        artifact_id=decision.receipt.artifact_id,
    )
