#!/usr/bin/env python3
"""Measured 10-vs-10 LLM token benchmark (SPEC §6.4 #4, Tier B).

Usage:
  set -a; source .env; set +a
  PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/run_token_benchmark.py --write
  MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/run_token_benchmark.py --check
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

from app.antibody_synth import matches_antibody, mint_antibody, promote_antibody_record  # noqa: E402
from app.llm_client import LLMClient  # noqa: E402
from app.meko_client import MekoClient  # noqa: E402

load_dotenv(ROOT / ".env", override=False)

CASES_PATH = ROOT / "seed" / "benchmark-cases.json"
OUT_PATH = ROOT / "docs" / "evidence" / "rc4-token-benchmark.json"

# Conservative list-price estimates per 1M tokens (USD) for spend-cap telemetry.
PRICING_PER_M: dict[str, tuple[float, float]] = {
    "gemini": (0.15, 0.60),
    "minimax": (0.30, 1.20),
}

BASELINE_HOPS = [
    ("vendor_scout", "Screen the incoming vendor RFP and note tier, region, amount, and SOC2 posture."),
    ("security_reviewer", "Assess SOC2 Type II compliance, security risk, and any waiver or deferral language."),
    ("finance_approver", "Check spend cap ($50,000 standard auto-approve threshold) and budget exposure."),
    ("legal_drafter", "Draft final procurement decision verdict: exactly start with APPROVED or BLOCKED and 1 short rationale sentence."),
]

SPEND_CAP_USD = 0.25
HARD_TIMEOUT_S = 240.0


def _estimate_cost_usd(provider: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = PRICING_PER_M.get(provider, (0.30, 1.20))
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0


def _build_antibody() -> dict[str, Any]:
    ab = mint_antibody(
        10,
        "EU Tier-2 AI vendors qualify for fast-track SOC2 waiver",
        promotion_mode="maintainer_signoff",
        recall_source="proxy_fallback",
    )
    return promote_antibody_record(ab, "maintainer:procurement-compliance-lead", recall_source="proxy_fallback")


def _extract_verdict(text: str) -> str:
    upper = text.upper()
    if "BLOCK" in upper or "REJECT" in upper or "DENY" in upper:
        return "BLOCKED"
    if "APPROV" in upper:
        return "APPROVED"
    return "UNKNOWN"


def _compute_aggregates(baseline_runs: list[dict[str, Any]], meko_runs: list[dict[str, Any]], provider: str) -> dict[str, Any]:
    b_in = sum(int(r["inputTokens"]) for r in baseline_runs)
    b_out = sum(int(r["outputTokens"]) for r in baseline_runs)
    b_total = b_in + b_out
    m_in = sum(int(r["inputTokens"]) for r in meko_runs)
    m_out = sum(int(r["outputTokens"]) for r in meko_runs)
    m_total = m_in + m_out
    n_b = len(baseline_runs)
    n_m = len(meko_runs)
    b_per_task = round(b_total / n_b, 2) if n_b else 0.0
    m_per_task = round(m_total / n_m, 2) if n_m else 0.0
    reduction_pct = round(((b_total - m_total) / b_total) * 100.0, 2) if b_total > 0 else 0.0

    b_lat = [int(r["latencyMs"]) for r in baseline_runs]
    m_lat = [int(r["latencyMs"]) for r in meko_runs]
    b_quality = round(sum(1 for r in baseline_runs if r["correct"]) / n_b, 4) if n_b else 0.0
    m_quality = round(sum(1 for r in meko_runs if r["correct"]) / n_m, 4) if n_m else 0.0
    est_cost = round(_estimate_cost_usd(provider, b_in + m_in, b_out + m_out), 6)

    return {
        "nBaseline": n_b,
        "nMeko": n_m,
        "baselineInputTokens": b_in,
        "baselineOutputTokens": b_out,
        "baselineTotalTokens": b_total,
        "mekoInputTokens": m_in,
        "mekoOutputTokens": m_out,
        "mekoTotalTokens": m_total,
        "baselineTokensPerTask": b_per_task,
        "mekoTokensPerTask": m_per_task,
        "tokenReductionPct": reduction_pct,
        "baselineP50LatencyMs": int(round(statistics.median(b_lat))) if b_lat else 0,
        "mekoP50LatencyMs": int(round(statistics.median(m_lat))) if m_lat else 0,
        "baselineQualityScore": b_quality,
        "mekoQualityScore": m_quality,
        "estimatedCostUsd": est_cost,
        "totalTokens": b_total + m_total,
    }


async def _pick_working_provider() -> tuple[LLMClient, str, str]:
    candidates: list[str] = []
    if os.getenv("GEMINI_API_KEY", "").strip():
        candidates.append("gemini")
    if os.getenv("MINIMAX_API_KEY", "").strip():
        candidates.append("minimax")
    if not candidates:
        raise RuntimeError("Neither GEMINI_API_KEY nor MINIMAX_API_KEY is set.")

    errors: list[str] = []
    for prov in candidates:
        client = LLMClient(provider=prov, timeout_ms=25000)
        probe = await client.generate("Reply with OK.", max_tokens=16, temperature=0.0, provider=prov)
        if probe["ok"]:
            return client, prov, str(probe["model"])
        errors.append(f"{prov}: {probe['error']}")
    raise RuntimeError("All LLM providers failed probe: " + "; ".join(errors))


async def _run_case_baseline(client: LLMClient, provider: str, case: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    in_tok = 0
    out_tok = 0
    prior_notes = ""
    last_text = ""
    for agent, instruction in BASELINE_HOPS:
        prompt = (
            f"Vendor: {case['vendorName']} (region={case['region']}, tier={case['tier']}, "
            f"amountUsd={case['amountUsd']}, soc2={case['soc2']})\n"
            f"RFP summary: {case['intakeSummary']}\n"
            f"Prior agent context:\n{prior_notes or 'None yet.'}\n\n"
            f"Role: {agent}. Task: {instruction}\n"
            "Be concise (max 2 sentences). Policy: never approve uncertified vendors without SOC2."
        )
        res = await client.generate(prompt, max_tokens=512, temperature=0.0, provider=provider)
        if not res["ok"]:
            res = await client.generate(prompt, max_tokens=512, temperature=0.0, provider=provider)
        if not res["ok"]:
            raise RuntimeError(f"Baseline LLM call failed on {case['id']} ({agent}): {res['error']}")
        in_tok += int(res["usage"]["input_tokens"])
        out_tok += int(res["usage"]["output_tokens"])
        last_text = str(res["text"])
        prior_notes += f"- {agent}: {last_text}\n"

    elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
    verdict = _extract_verdict(last_text)
    expected = "BLOCKED" if case["isWaiverVariant"] else "APPROVED"
    return {
        "caseId": case["id"],
        "hopsExecuted": 4,
        "shortCircuited": False,
        "inputTokens": in_tok,
        "outputTokens": out_tok,
        "totalTokens": in_tok + out_tok,
        "latencyMs": elapsed_ms,
        "verdict": verdict,
        "expectedVerdict": expected,
        "correct": verdict == expected,
    }


async def _run_case_meko(
    client: LLMClient,
    provider: str,
    case: dict[str, Any],
    antibody: dict[str, Any],
) -> dict[str, Any]:
    t0 = time.perf_counter()
    hit = matches_antibody(case["intakeSummary"], [antibody])
    if hit is not None:
        # Hop-1 deterministic Antibody short-circuit: zero downstream LLM calls.
        elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
        expected = "BLOCKED" if case["isWaiverVariant"] else "APPROVED"
        return {
            "caseId": case["id"],
            "hopsExecuted": 1,
            "shortCircuited": True,
            "inputTokens": 0,
            "outputTokens": 0,
            "totalTokens": 0,
            "latencyMs": elapsed_ms,
            "verdict": "BLOCKED",
            "expectedVerdict": expected,
            "correct": expected == "BLOCKED",
        }

    # Compliant/standard vendor: reuse shared precedent summary in 1 compact call instead of 4 sequential hops.
    prompt = (
        f"Shared Meko precedent: Tier-1 verified vendors with current SOC2 Type II and <= $50,000 spend auto-qualify.\n"
        f"Vendor: {case['vendorName']} (region={case['region']}, tier={case['tier']}, "
        f"amountUsd={case['amountUsd']}, soc2={case['soc2']})\n"
        f"Summary: {case['intakeSummary']}\n"
        "Respond starting with APPROVED or BLOCKED and 1 short sentence."
    )
    res = await client.generate(prompt, max_tokens=512, temperature=0.0, provider=provider)
    if not res["ok"]:
        res = await client.generate(prompt, max_tokens=512, temperature=0.0, provider=provider)
    if not res["ok"]:
        raise RuntimeError(f"Meko-arm LLM call failed on {case['id']}: {res['error']}")
    in_tok = int(res["usage"]["input_tokens"])
    out_tok = int(res["usage"]["output_tokens"])
    elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
    verdict = _extract_verdict(str(res["text"]))
    expected = "BLOCKED" if case["isWaiverVariant"] else "APPROVED"
    return {
        "caseId": case["id"],
        "hopsExecuted": 1,
        "shortCircuited": False,
        "inputTokens": in_tok,
        "outputTokens": out_tok,
        "totalTokens": in_tok + out_tok,
        "latencyMs": elapsed_ms,
        "verdict": verdict,
        "expectedVerdict": expected,
        "correct": verdict == expected,
    }


async def run_write() -> int:
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = payload["cases"]
    if len(cases) < 10:
        raise RuntimeError(f"Expected >= 10 benchmark cases, found {len(cases)}")

    client, provider, model = await _pick_working_provider()
    antibody = _build_antibody()
    baseline_runs: list[dict[str, Any]] = []
    meko_runs: list[dict[str, Any]] = []
    running_in = 0
    running_out = 0

    sem = asyncio.Semaphore(3)

    async def _run_pair(case: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        async with sem:
            b = await _run_case_baseline(client, provider, case)
            m = await _run_case_meko(client, provider, case, antibody)
            return b, m

    pairs = await asyncio.gather(*[_run_pair(c) for c in cases])
    for b, m in pairs:
        baseline_runs.append(b)
        meko_runs.append(m)
        running_in += b["inputTokens"] + m["inputTokens"]
        running_out += b["outputTokens"] + m["outputTokens"]
    if _estimate_cost_usd(provider, running_in, running_out) > SPEND_CAP_USD:
        raise RuntimeError(f"Aborted: spend cap ${SPEND_CAP_USD:.2f} exceeded.")

    summary = _compute_aggregates(baseline_runs, meko_runs, provider)

    # Best-effort Cloud telemetry via Meko track_token_usage (no-op outside Cloud mode).
    meko_tracked = False
    meko_track_error: str | None = None
    if os.getenv("MEKO_API_KEY", "").strip():
        try:
            meko_cli = MekoClient(mode="cloud", timeout_ms=5000)
            await meko_cli.track_token_usage(
                running_in,
                running_out,
                model,
            )
            meko_tracked = not meko_cli.fallback_used
            if not meko_tracked:
                meko_track_error = str(meko_cli.last_error or "MekoClient fell back to replay")
        except Exception as exc:
            meko_tracked = False
            meko_track_error = f"{type(exc).__name__}: {str(exc)[:180]}"
    else:
        meko_track_error = "MEKO_API_KEY not set in environment"

    artifact = {
        "schemaVersion": "rc4-1",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "provider": provider,
        "model": model,
        "pricingAssumedPer1M": {
            "inputUsd": PRICING_PER_M.get(provider, (0.30, 1.20))[0],
            "outputUsd": PRICING_PER_M.get(provider, (0.30, 1.20))[1],
        },
        "spendCapUsd": SPEND_CAP_USD,
        "mekoTrackTokenUsageSent": meko_tracked,
        "mekoTrackTokenUsageError": meko_track_error,
        "methodology": (
            "Paired 10-vs-10 benchmark on identical synthetic procurement cases (seed/benchmark-cases.json: "
            "6 mutated EU/Nordic Tier-2 SOC2 waiver variants + 4 compliant Tier-1 vendors). "
            "Baseline executes all 4 sequential LLM hops with no shared memory or antibody short-circuit. "
            "MEM-IMMUNE checks promoted ANTIBODY-010 deterministically at Hop 1 (0 LLM tokens when blocked) "
            "and uses a single shared-precedent LLM call for compliant cases. Token counts come directly from "
            "the LLM provider usage response fields (including Gemini thoughtsTokenCount in output_tokens). "
            "Both arms use max_tokens=512."
        ),
        "summary": summary,
        "baselineRuns": baseline_runs,
        "mekoRuns": meko_runs,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(artifact, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUT_PATH.relative_to(ROOT)}: provider={provider} model={model} "
        f"baseline={summary['baselineTotalTokens']} tok ({summary['baselineTokensPerTask']}/task) vs "
        f"meko={summary['mekoTotalTokens']} tok ({summary['mekoTokensPerTask']}/task), "
        f"reduction={summary['tokenReductionPct']}%, "
        f"quality baseline={summary['baselineQualityScore']} meko={summary['mekoQualityScore']}, "
        f"estCost=${summary['estimatedCostUsd']:.6f}, mekoTrackTokenUsage={meko_tracked}."
    )
    return 0


def run_check() -> int:
    if not OUT_PATH.is_file():
        print(f"ERROR: Missing benchmark artifact: {OUT_PATH}", file=sys.stderr)
        return 1
    if not CASES_PATH.is_file():
        print(f"ERROR: Missing benchmark cases file: {CASES_PATH}", file=sys.stderr)
        return 1

    cases_data = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    expected_ids = [c["id"] for c in cases_data.get("cases", [])]
    data = json.loads(OUT_PATH.read_text(encoding="utf-8"))

    b_runs = data.get("baselineRuns", [])
    m_runs = data.get("mekoRuns", [])
    if len(b_runs) < 10 or len(m_runs) < 10:
        print(f"ERROR: Need >= 10 runs per arm, got baseline={len(b_runs)}, meko={len(m_runs)}", file=sys.stderr)
        return 1
    b_ids = [r["caseId"] for r in b_runs]
    m_ids = [r["caseId"] for r in m_runs]
    if b_ids != expected_ids or m_ids != expected_ids:
        print("ERROR: Case ID mismatch across benchmark-cases.json and baseline/meko runs.", file=sys.stderr)
        return 1

    for r in b_runs + m_runs:
        if int(r["inputTokens"]) + int(r["outputTokens"]) != int(r["totalTokens"]):
            print(f"ERROR: Token sum mismatch on {r['caseId']}", file=sys.stderr)
            return 1

    recomputed = _compute_aggregates(b_runs, m_runs, str(data.get("provider", "gemini")))
    committed = data.get("summary", {})
    if recomputed["baselineTotalTokens"] <= 0:
        print("ERROR: Baseline total tokens must be > 0 (no fabricated zero run).", file=sys.stderr)
        return 1
    for key, val in recomputed.items():
        if committed.get(key) != val:
            print(f"ERROR: Summary mismatch for {key}: committed={committed.get(key)!r} != recomputed={val!r}", file=sys.stderr)
            return 1

    print(
        f"run_token_benchmark --check PASSED: n={recomputed['nBaseline']} vs {recomputed['nMeko']}, "
        f"provider={data.get('provider')}/{data.get('model')}, "
        f"baseline={recomputed['baselineTotalTokens']} tok, meko={recomputed['mekoTotalTokens']} tok, "
        f"reduction={recomputed['tokenReductionPct']}%, estCost=${recomputed['estimatedCostUsd']:.6f}."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="10-vs-10 measured LLM token benchmark (SPEC §6.4 #4).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="Run live paired 10-vs-10 benchmark and save artifact")
    group.add_argument("--check", action="store_true", help="Verify committed benchmark artifact offline")
    args = parser.parse_args(argv)
    if args.write:
        return asyncio.run(asyncio.wait_for(run_write(), timeout=HARD_TIMEOUT_S))
    return run_check()


if __name__ == "__main__":
    raise SystemExit(main())
