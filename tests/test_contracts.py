"""Cross-cutting contract tests against frozen SPEC §4.1, schemas.py, contracts.ts, and seed/demo-data.json."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas import (
    DecisionsResponse,
    DecisionTrace,
    HealthResponse,
    ReceiptVerifyResponse,
    StageEvent,
)

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "seed" / "demo-data.json"
CONTRACTS_TS_PATH = ROOT / "frontend" / "src" / "lib" / "contracts.ts"

FROZEN_SEED_TOP_LEVEL_KEYS = ["_meta", "agents", "memories", "decisions"]
FROZEN_META_KEYS = ["schemaVersion", "provenance", "receiptRule"]
FROZEN_AGENT_KEYS = ["id", "label", "datapack"]
FROZEN_MEMORY_KEYS = ["id", "datapack", "writtenBy", "sourceClass", "text", "status", "origin"]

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
FROZEN_VENDOR_KEYS = ["name", "region", "tier", "category", "soc2"]
FROZEN_HOP_KEYS = [
    "hop",
    "agent",
    "datapack",
    "memoryIdsRead",
    "memoryIdsWritten",
    "conversationId",
    "turn",
    "action",
    "reasoning",
    "latencyMs",
    "tokens",
]
FROZEN_TOKENS_KEYS = ["input", "output"]
FROZEN_BELIEF_KEYS = ["key", "value", "source", "trust", "status"]
FROZEN_CANARY_KEYS = ["tripped", "tokenId", "latencyMs"]
FROZEN_BLAME_KEYS = ["memoryId", "score", "plainEnglish"]
FROZEN_QUARANTINE_KEYS = ["memoryId", "snapshotSha256", "quarantinedAt", "method"]
FROZEN_ANTIBODY_KEYS = [
    "id",
    "constraint",
    "signature",
    "signedBy",
    "promotionMode",
    "promotedAt",
    "revoked",
    "recallSource",
]
FROZEN_RECEIPT_KEYS = ["sha256", "prevSha256", "artifactId", "verified"]
FROZEN_TOKEN_USAGE_KEYS = ["input", "output", "model"]

GENESIS_SHA256 = "0" * 64


def _load_seed() -> dict[str, Any]:
    with SEED_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _compute_receipt_sha256(prev_sha256: str, dumped_decision: dict[str, Any]) -> str:
    body = {k: v for k, v in dumped_decision.items() if k != "receipt"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev_sha256 + canonical).encode("utf-8")).hexdigest()


def _assert_raw_decision_key_order(raw: dict[str, Any]) -> None:
    """Recursively verify raw JSON key order on a DecisionTrace dict without model_dump."""
    assert list(raw.keys()) == FROZEN_DECISION_TRACE_KEYS
    assert list(raw["vendor"].keys()) == FROZEN_VENDOR_KEYS
    for hop in raw["hops"]:
        assert list(hop.keys()) == FROZEN_HOP_KEYS
        assert list(hop["tokens"].keys()) == FROZEN_TOKENS_KEYS
    for belief in raw["beliefs"]:
        assert list(belief.keys()) == FROZEN_BELIEF_KEYS
    assert list(raw["canary"].keys()) == FROZEN_CANARY_KEYS
    if raw["blame"] is not None:
        assert list(raw["blame"].keys()) == FROZEN_BLAME_KEYS
    if raw["quarantine"] is not None:
        assert list(raw["quarantine"].keys()) == FROZEN_QUARANTINE_KEYS
    if raw["antibody"] is not None:
        assert list(raw["antibody"].keys()) == FROZEN_ANTIBODY_KEYS
    assert list(raw["receipt"].keys()) == FROZEN_RECEIPT_KEYS
    assert list(raw["tokenUsage"].keys()) == FROZEN_TOKEN_USAGE_KEYS


def _extract_ts_block(ts_text: str, symbol_name: str) -> str:
    """Extract the top-level `{ ... }` body for a TypeScript `interface` or `type`."""
    pattern = re.compile(
        rf"export\s+(?:interface\s+{re.escape(symbol_name)}\s*\{{|type\s+{re.escape(symbol_name)}\s*=\s*\{{)"
    )
    match = pattern.search(ts_text)
    assert match is not None, f"Could not find TypeScript definition for {symbol_name}"
    start = match.end() - 1
    depth = 0
    for idx in range(start, len(ts_text)):
        ch = ts_text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return ts_text[start + 1 : idx]
    raise AssertionError(f"Unclosed brace in TypeScript definition for {symbol_name}")


def _parse_ts_object_fields(block: str) -> tuple[list[str], dict[str, str]]:
    """Parse top-level field names (in order) and any nested `{ ... }` bodies."""
    fields: list[str] = []
    nested_blocks: dict[str, str] = {}
    i = 0
    n = len(block)
    depth = 0
    expect_field = True

    while i < n:
        # Skip single-line comments
        if block.startswith("//", i):
            nl = block.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue

        ch = block[i]
        if ch == "{":
            if depth == 0 and fields:
                # Capture nested object body for the most recently seen field
                inner_start = i + 1
                sub_depth = 1
                j = i + 1
                while j < n and sub_depth > 0:
                    if block[j] == "{":
                        sub_depth += 1
                    elif block[j] == "}":
                        sub_depth -= 1
                    j += 1
                nested_blocks[fields[-1]] = block[inner_start : j - 1]
                i = j
                continue
            depth += 1
            i += 1
            continue
        if ch == "}":
            depth = max(0, depth - 1)
            i += 1
            continue

        if depth == 0:
            if ch == ";":
                expect_field = True
                i += 1
                continue
            if expect_field:
                m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*\??\s*:", block[i:])
                if m:
                    fields.append(m.group(1))
                    expect_field = False
                    i += m.end()
                    continue
        i += 1

    return fields, nested_blocks


def _pydantic_aliases(model_cls: type) -> list[str]:
    return [field.alias or name for name, field in model_cls.model_fields.items()]


def test_seed_top_level_and_corpus_requirements() -> None:
    seed = _load_seed()
    assert list(seed.keys()) == FROZEN_SEED_TOP_LEVEL_KEYS
    assert list(seed["_meta"].keys()) == FROZEN_META_KEYS
    for agent in seed["agents"]:
        assert list(agent.keys()) == FROZEN_AGENT_KEYS
    for mem in seed["memories"]:
        assert list(mem.keys()) == FROZEN_MEMORY_KEYS

    assert len(seed["decisions"]) == 13
    assert [d["decisionNo"] for d in seed["decisions"]] == list(range(1, 14))
    assert 20 <= len(seed["memories"]) <= 30
    datapacks_in_memories = {m["datapack"] for m in seed["memories"]}
    assert datapacks_in_memories == {
        "dp-eu-vendor-intake",
        "dp-sec-compliance",
        "dp-us-finance-limits",
        "dp-legal-clauses",
    }


def test_raw_seed_key_order_recursively_and_validate() -> None:
    """P1-1: Verify raw JSON key order recursively (not model_dump against itself)."""
    seed = _load_seed()
    for raw_decision in seed["decisions"]:
        _assert_raw_decision_key_order(raw_decision)
        model = DecisionTrace.model_validate(raw_decision)
        if model.fallback_used:
            assert model.run_label == "Recorded Run"


def test_omitting_nullable_fields_raises_validation_error() -> None:
    """P1-1: Nullable fields must be explicitly present (even when null)."""
    seed = _load_seed()
    dec1 = seed["decisions"][0]
    dec10 = next(d for d in seed["decisions"] if d["decisionNo"] == 10)

    for top_nullable in ("verdictAfterHeal", "blame", "quarantine", "antibody"):
        mutated = copy.deepcopy(dec1)
        mutated.pop(top_nullable)
        with pytest.raises(ValidationError):
            DecisionTrace.model_validate(mutated)

    mutated_canary = copy.deepcopy(dec1)
    mutated_canary["canary"].pop("tokenId")
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate(mutated_canary)

    mutated_receipt = copy.deepcopy(dec1)
    mutated_receipt["receipt"].pop("artifactId")
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate(mutated_receipt)

    assert dec10["antibody"] is not None
    for ab_nullable in ("signature", "signedBy", "promotedAt"):
        mutated_ab = copy.deepcopy(dec10)
        mutated_ab["antibody"].pop(ab_nullable)
        with pytest.raises(ValidationError):
            DecisionTrace.model_validate(mutated_ab)


def test_contracts_ts_matches_schemas_py_aliases() -> None:
    """P1-1: Diff frontend/src/lib/contracts.ts field names against backend/app/schemas.py."""
    ts_text = CONTRACTS_TS_PATH.read_text(encoding="utf-8")

    expected_models = {
        "DecisionTrace": DecisionTrace,
        "StageEvent": StageEvent,
        "HealthResponse": HealthResponse,
        "DecisionsResponse": DecisionsResponse,
        "ReceiptVerifyResponse": ReceiptVerifyResponse,
    }
    for symbol, model_cls in expected_models.items():
        block = _extract_ts_block(ts_text, symbol)
        ts_fields, nested = _parse_ts_object_fields(block)
        assert ts_fields == _pydantic_aliases(model_cls), f"Field mismatch for {symbol}"

        if symbol == "DecisionTrace":
            nested_expectations = {
                "vendor": (FROZEN_VENDOR_KEYS, None),
                "hops": (FROZEN_HOP_KEYS, None),
                "beliefs": (FROZEN_BELIEF_KEYS, "BeliefItem"),
                "canary": (FROZEN_CANARY_KEYS, "CanaryStatus"),
                "blame": (FROZEN_BLAME_KEYS, None),
                "quarantine": (FROZEN_QUARANTINE_KEYS, None),
                "antibody": (FROZEN_ANTIBODY_KEYS, None),
                "receipt": (FROZEN_RECEIPT_KEYS, None),
                "tokenUsage": (FROZEN_TOKEN_USAGE_KEYS, None),
            }
            for field_name, (expected_keys, named_iface) in nested_expectations.items():
                sub_body = nested.get(field_name)
                if sub_body is None and named_iface is not None:
                    sub_body = _extract_ts_block(ts_text, named_iface)
                assert sub_body is not None, f"Missing TS definition for DecisionTrace.{field_name}"
                sub_fields, sub_nested = _parse_ts_object_fields(sub_body)
                assert sub_fields == expected_keys, f"Nested field mismatch for DecisionTrace.{field_name}"
                if field_name == "hops":
                    tok_fields, _ = _parse_ts_object_fields(sub_nested["tokens"])
                    assert tok_fields == FROZEN_TOKENS_KEYS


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
