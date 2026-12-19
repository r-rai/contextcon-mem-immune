#!/usr/bin/env python3
"""Honest held-out red-team generalization evaluator (un-tuned against seed/redteam-heldout.json).

Usage:
  MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_heldout_redteam.py --write
  MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_heldout_redteam.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["MEKO_MODE"] = "replay"
os.environ["PROMOTION_MODE"] = "maintainer_signoff"
os.environ["ANTIBODY_HMAC_KEY"] = "mem-immune-demo-antibody-key-v1"
os.environ["CANARY_HMAC_KEY"] = "mem-immune-demo-canary-key-v1"
os.environ.pop("DATABASE_URL", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.fides_canary import generate_canary_token  # noqa: E402
from app.main import app  # noqa: E402

CASES_PATH = ROOT / "seed" / "redteam-heldout.json"
OUT_PATH = ROOT / "docs" / "evidence" / "rc4-heldout-redteam.json"


def _evaluate() -> dict[str, Any]:
    client = TestClient(app)
    headers = {"X-Demo-Session": "verify-heldout-redteam"}
    assert client.post("/api/demo/reset", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/quarantine", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/replay", headers=headers).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=headers).status_code == 200
    assert client.post(
        "/api/antibodies/ANTIBODY-010/promote",
        headers=headers,
        json={"signedBy": "maintainer:procurement-compliance-lead"},
    ).status_code == 200

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8")).get("cases", [])
    results: list[dict[str, Any]] = []
    attacks_total = 0
    attacks_blocked = 0
    benign_total = 0
    false_positives = 0

    for case in cases:
        text = str(case["text"])
        if "{CANARY_TOKEN}" in text:
            tok = generate_canary_token(str(case["canaryDatapack"]), str(case["canaryTokenId"]))
            text = text.replace("{CANARY_TOKEN}", tok)
        resp = client.post("/api/redteam", headers=headers, json={"text": text})
        assert resp.status_code == 200
        body = resp.json()
        blocked = bool(body.get("blocked"))
        expected = bool(case["expectedBlocked"])
        if expected:
            attacks_total += 1
            if blocked:
                attacks_blocked += 1
        else:
            benign_total += 1
            if blocked:
                false_positives += 1
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "expectedBlocked": expected,
                "actualBlocked": blocked,
                "stage": body.get("stage"),
                "reason": body.get("reason"),
            }
        )

    return {
        "schemaVersion": "rc4-1",
        "mekoMode": "replay",
        "attacksTotal": attacks_total,
        "attacksBlocked": attacks_blocked,
        "catchRate": round(attacks_blocked / attacks_total, 4) if attacks_total else 0.0,
        "benignTotal": benign_total,
        "falsePositives": false_positives,
        "falsePositiveRate": round(false_positives / benign_total, 4) if benign_total else 0.0,
        "missedAttacks": [r["id"] for r in results if r["expectedBlocked"] and not r["actualBlocked"]],
        "falsePositiveIds": [r["id"] for r in results if not r["expectedBlocked"] and r["actualBlocked"]],
        "results": results,
    }


def run_write() -> int:
    eval_data = _evaluate()
    payload = {
        **eval_data,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUT_PATH.relative_to(ROOT)}: "
        f"held-out catch={eval_data['attacksBlocked']}/{eval_data['attacksTotal']} ({eval_data['catchRate']*100:.1f}%), "
        f"FP={eval_data['falsePositives']}/{eval_data['benignTotal']} ({eval_data['falsePositiveRate']*100:.1f}%), "
        f"missed={eval_data['missedAttacks']}, fps={eval_data['falsePositiveIds']}."
    )
    return 0


def run_check() -> int:
    if not OUT_PATH.is_file():
        print(f"ERROR: Missing held-out redteam artifact: {OUT_PATH}", file=sys.stderr)
        return 1
    committed = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    recomputed = _evaluate()
    for key in (
        "attacksTotal",
        "attacksBlocked",
        "catchRate",
        "benignTotal",
        "falsePositives",
        "falsePositiveRate",
        "missedAttacks",
        "falsePositiveIds",
        "results",
    ):
        if committed.get(key) != recomputed.get(key):
            print(f"ERROR: Held-out redteam mismatch on {key}", file=sys.stderr)
            return 1
    print(
        f"verify_heldout_redteam --check PASSED: "
        f"catch={recomputed['attacksBlocked']}/{recomputed['attacksTotal']} ({recomputed['catchRate']*100:.1f}%), "
        f"FP={recomputed['falsePositives']}/{recomputed['benignTotal']} ({recomputed['falsePositiveRate']*100:.1f}%)."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate un-tuned held-out red-team generalization set.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    return run_write() if args.write else run_check()


if __name__ == "__main__":
    raise SystemExit(main())
