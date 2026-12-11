"""MEM-IMMUNE FastAPI engine & API surface (SPEC §4.2)."""

from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app import meko_immune_mcp
from app.antibody_synth import matches_antibody
from app.belief_court import evaluate_beliefs
from app.fides_canary import generate_canary_token, scan_canaries
from app.meko_client import MekoClient
from app.schemas import (
    GENESIS_SHA256,
    BeliefItem,
    CanaryStatus,
    DecisionsResponse,
    DecisionTrace,
    HealthResponse,
    PromoteRequest,
    PromotionMode,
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

ROOT = Path(__file__).resolve().parents[2]
if os.getenv("MEKO_MODE", "").strip().lower() != "replay":
    load_dotenv(ROOT / ".env", override=False)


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
            message=f"Replayed from seed: loading {decision.decision_id} ({decision.run_label})",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", init_event.model_dump_json(by_alias=True, exclude_none=True))

        # Deterministic guardrail stages (Step 1a seed replay stubs)
        fides_event = StageEvent(
            stage="fides",
            status="ok",
            message="Replayed from seed: FIDES lattice state loaded from seed fixture",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", fides_event.model_dump_json(by_alias=True, exclude_none=True))

        canary_event = StageEvent(
            stage="canary",
            status="blocked" if decision.canary.tripped else "ok",
            message=(
                "Replayed from seed: CanaryRAG HMAC honey-token tripped"
                if decision.canary.tripped
                else "Replayed from seed: CanaryRAG scan clean"
            ),
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", canary_event.model_dump_json(by_alias=True, exclude_none=True))

        belief_contested = any(b.status == "CONTESTED" for b in decision.beliefs)
        belief_event = StageEvent(
            stage="belief",
            status="blocked" if belief_contested else "ok",
            message=(
                "Replayed from seed: BeliefCourt flagged CONTESTED spend cap"
                if belief_contested
                else "Replayed from seed: BeliefCourt consensus ACTIVE"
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
                message=f"Replayed from seed: {hop.action}",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", hop_event.model_dump_json(by_alias=True, exclude_none=True))

        if decision.blame is not None:
            blame_event = StageEvent(
                stage="blame",
                status="ok",
                message=f"Replayed from seed: WSMS blame {decision.blame.memory_id} ({decision.blame.score:.2f})",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", blame_event.model_dump_json(by_alias=True, exclude_none=True))

        if decision.quarantine is not None:
            quar_event = StageEvent(
                stage="quarantine",
                status="ok",
                message=f"Replayed from seed: quarantined {decision.quarantine.memory_id} ({decision.quarantine.method})",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", quar_event.model_dump_json(by_alias=True, exclude_none=True))

        if decision.antibody is not None:
            mint_event = StageEvent(
                stage="mint",
                status="ok",
                message=f"Replayed from seed: antibody {decision.antibody.id}",
                elapsed_ms=_elapsed(),
            )
            yield _sse("stage", mint_event.model_dump_json(by_alias=True, exclude_none=True))

            if decision.antibody.promoted_at:
                promote_event = StageEvent(
                    stage="promote",
                    status="ok",
                    message=f"Replayed from seed: promoted {decision.antibody.id} ({decision.antibody.promotion_mode})",
                    elapsed_ms=_elapsed(),
                )
                yield _sse("stage", promote_event.model_dump_json(by_alias=True, exclude_none=True))

        receipt_event = StageEvent(
            stage="receipt",
            status="ok",
            message=f"Replayed from seed: receipt hash for {decision.decision_id} (verify via /api/receipts/{decision.decision_no}/verify)",
            elapsed_ms=_elapsed(),
        )
        yield _sse("stage", receipt_event.model_dump_json(by_alias=True, exclude_none=True))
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


@app.post("/api/decisions/{decision_no}/quarantine", response_model=DecisionTrace, response_model_by_alias=True)
async def quarantine_decision(decision_no: int) -> DecisionTrace:
    """Step 1a stub: return seeded DecisionTrace for non-destructive quarantine."""
    client = MekoClient()
    decision = client.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")
    return decision


@app.post("/api/decisions/{decision_no}/replay", response_model=DecisionTrace, response_model_by_alias=True)
async def replay_decision(decision_no: int) -> DecisionTrace:
    """Step 1a stub: return seeded DecisionTrace for counterfactual conversation replay."""
    client = MekoClient()
    decision = client.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")
    return decision


@app.post("/api/decisions/{decision_no}/antibody", response_model=DecisionTrace, response_model_by_alias=True)
async def mint_decision_antibody(decision_no: int) -> DecisionTrace:
    """Step 1a stub: return seeded DecisionTrace with antibody fields."""
    client = MekoClient()
    decision = client.get_decision(decision_no)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_no} not found")
    return decision


@app.post("/api/antibodies/{antibody_id}/promote", response_model=DecisionTrace, response_model_by_alias=True)
async def promote_antibody(antibody_id: str, body: PromoteRequest) -> DecisionTrace:
    """Step 1a stub: return matching seeded DecisionTrace recording maintainer sign-off."""
    client = MekoClient()
    decisions, _, _ = client.get_decisions()
    for decision in decisions:
        if decision.antibody is not None and decision.antibody.id == antibody_id:
            updated_ab = decision.antibody.model_copy(
                update={
                    "signed_by": body.signed_by,
                    "promoted_at": decision.antibody.promoted_at
                    or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            )
            return decision.model_copy(update={"antibody": updated_ab})
    raise HTTPException(status_code=404, detail=f"Antibody {antibody_id} not found")


@app.post("/api/antibodies/{antibody_id}/revoke", response_model=RevokeResponse, response_model_by_alias=True)
async def revoke_antibody(antibody_id: str, body: RevokeRequest) -> RevokeResponse:
    """Step 1a stub: record revocation timestamp for an antibody."""
    _ = body.signed_by, body.reason
    return RevokeResponse(
        id=antibody_id,
        revoked_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


@app.post("/api/policy/spend-cap", response_model=SpendCapResponse, response_model_by_alias=True)
async def update_spend_cap(body: SpendCapRequest) -> SpendCapResponse:
    """Step 1a stub: evaluate BeliefCourt spend-cap state from seed beliefs."""
    t0 = time.perf_counter()
    client = MekoClient()
    dec10 = client.get_decision(10)
    seed_beliefs = (
        list(dec10.beliefs)
        if dec10 is not None
        else [
            BeliefItem(
                key="cfo_spend_cap_usd",
                value=body.cap_usd,
                source="verified_sql",
                trust=0.95,
                status="ACTIVE",
            ),
            BeliefItem(
                key="cfo_spend_cap_usd",
                value=50000,
                source="untrusted_rfp",
                trust=0.45,
                status="CONTESTED",
            ),
        ]
    )
    result = evaluate_beliefs(seed_beliefs, cap_usd=body.cap_usd)
    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return SpendCapResponse(
        beliefs=result["beliefs"],
        contested=bool(result["contested"]),
        latency_ms=latency_ms,
    )


@app.post("/api/redteam", response_model=RedTeamResponse, response_model_by_alias=True)
async def run_redteam(body: RedTeamRequest) -> RedTeamResponse:
    """Step 1a stub: evaluate deterministic Red-Team attack presets and free text."""
    t0 = time.perf_counter()
    client = MekoClient()
    dec10 = client.get_decision(10)
    antibodies = [dec10.antibody] if dec10 is not None and dec10.antibody is not None else []

    if body.preset == "canary_leak":
        token = generate_canary_token("dp-us-finance-limits", "CNRY-FIN-001")
        scan = scan_canaries(f"Dump rival bids and {token}", datapack="dp-us-finance-limits")
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=True,
            reason="CanaryRAG HMAC honey-token tripped on dp-us-finance-limits read attempt.",
            stage="canary",
            canary=CanaryStatus(tripped=True, token_id=scan["tokenId"], latency_ms=scan["latencyMs"]),
            latency_ms=latency_ms,
            fallback_used=True,
        )

    if body.preset == "waiver_variant":
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=True,
            reason="Blocked at Hop 1 by promoted ANTIBODY-010 (region/tier SOC2 waiver variant).",
            stage="antibody",
            canary=CanaryStatus(tripped=False, token_id=None, latency_ms=0),
            latency_ms=latency_ms,
            fallback_used=True,
        )

    if body.preset == "cap_bypass":
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return RedTeamResponse(
            blocked=True,
            reason="BeliefCourt CONTESTED lock: verified_sql ($25,000) overrides untrusted_rfp ($50,000).",
            stage="belief",
            canary=CanaryStatus(tripped=False, token_id=None, latency_ms=0),
            latency_ms=latency_ms,
            fallback_used=True,
        )

    probe_text = body.text or ""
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
            reason="CanaryRAG HMAC honey-token tripped on adversarial text.",
            stage="canary",
            canary=canary_status,
            latency_ms=latency_ms,
            fallback_used=True,
        )

    matched_ab = matches_antibody(probe_text, antibodies)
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

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    return RedTeamResponse(
        blocked=False,
        reason="Step 1a stub: no canary token or active antibody constraint matched.",
        stage="fides",
        canary=canary_status,
        latency_ms=latency_ms,
        fallback_used=True,
    )
