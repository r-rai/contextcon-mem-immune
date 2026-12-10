"""Cross-cutting contract tests against frozen SPEC §4.1 and seed/demo-data.json."""

import hashlib
import json
from pathlib import Path

from app.schemas import DecisionTrace

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "seed" / "demo-data.json"

FROZEN_SEED_TOP_LEVEL_KEYS = ["_meta", "agents", "memories", "decisions"]
FROZEN_DECISION_TRACE_KEYS = [
    "decisionNo",
    "decisionId",
    "phase",
    "title",
    "vendor",
    "amountUsd",
    "verdict",
    "verdictAfterHeal",
    "hops",
    "beliefs",
    "canary",
    "blame",
    "quarantine",
    "antibody",
    "receipt",
    "tokenUsage",
    "latencyMs",
    "fallbackUsed",
    "runLabel",
]
GENESIS_SHA256 = "0" * 64


def _load_seed() -> dict:
    with SEED_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _compute_receipt_sha256(prev_sha256: str, dumped_decision: dict) -> str:
    body = {k: v for k, v in dumped_decision.items() if k != "receipt"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev_sha256 + canonical).encode("utf-8")).hexdigest()


def test_seed_top_level_keys() -> None:
    seed = _load_seed()
    assert list(seed.keys()) == FROZEN_SEED_TOP_LEVEL_KEYS
    assert len(seed["decisions"]) >= 3


def test_decisions_validate_and_match_frozen_field_order() -> None:
    seed = _load_seed()
    for raw_decision in seed["decisions"]:
        model = DecisionTrace.model_validate(raw_decision)
        dumped = model.model_dump(mode="json", by_alias=True)
        assert list(dumped.keys()) == FROZEN_DECISION_TRACE_KEYS
        if dumped["fallbackUsed"] is True:
            assert dumped["runLabel"] == "Recorded Run"


def test_receipt_chain_recomputes_deterministically() -> None:
    seed = _load_seed()
    prev_sha256 = GENESIS_SHA256

    for raw_decision in seed["decisions"]:
        model = DecisionTrace.model_validate(raw_decision)
        dumped = model.model_dump(mode="json", by_alias=True)
        receipt = dumped["receipt"]

        assert receipt["prevSha256"] == prev_sha256
        recomputed = _compute_receipt_sha256(prev_sha256, dumped)
        assert receipt["sha256"] == recomputed

        prev_sha256 = receipt["sha256"]
