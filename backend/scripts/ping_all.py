#!/usr/bin/env python3
"""CP1 Step 3 ping script: DB SELECT 1 + schema apply, MiniMax ping, Gemini ping.

Records results into docs/evidence/cp1-pings.json while preserving existing keys
(such as meko_cloud and meko_local). Never logs or writes API key values; prints
only a non-secret MiniMax key prefix (<= 6 chars) and total key length.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.llm_client import LLMClient  # noqa: E402

DEFAULT_OUTPUT = ROOT / "docs" / "evidence" / "cp2-pings.json"
DEFAULT_SCHEMA = BACKEND_DIR / "db" / "schema.sql"
MAIN_ENV_PATH = Path("/home/ravi/hackathons/contextcon-mem-immune/.env")
PINNED_MINIMAX_MODEL = "MiniMax-M4"
PINNED_GEMINI_MODEL = "gemini-3.8-flash"


def describe_key_prefix(key: str) -> dict[str, Any]:
    """Return non-secret prefix (<= 6 chars) and total length for pattern auditing."""
    if not key:
        return {"prefix": "", "length": 0}
    if "-" in key[:10]:
        parts = key.split("-")
        candidate = f"{parts[0]}-{parts[1]}-" if len(parts) >= 3 else f"{parts[0]}-"
        prefix = candidate[:6]
    else:
        prefix = key[:4]
    return {"prefix": prefix[:6], "length": len(key)}


def ping_database(database_url: str, schema_path: Path, timeout_s: float) -> dict[str, Any]:
    """Execute SELECT 1, version check, FOR UPDATE, WITH RECURSIVE, and schema.sql."""
    t0 = time.perf_counter()
    captured_at = datetime.now(timezone.utc).isoformat()
    if not database_url:
        return {
            "ok": False,
            "capturedAt": captured_at,
            "engine": None,
            "serverVersion": None,
            "select1": False,
            "forUpdateOk": False,
            "withRecursiveOk": False,
            "schemaApplied": False,
            "tables": [],
            "latencyMs": 0,
            "error": "DATABASE_URL is not set",
        }
    try:
        ddl = schema_path.read_text(encoding="utf-8")
        connect_timeout = max(int(round(timeout_s)), 1)
        with psycopg.connect(database_url, connect_timeout=connect_timeout) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                row = cur.fetchone()
                select_ok = bool(row and row[0] == 1)
                cur.execute("SELECT version()")
                ver_row = cur.fetchone()
                server_version = str(ver_row[0]) if ver_row and ver_row[0] else ""
                engine = (
                    "yugabytedb"
                    if ("YB-" in server_version or "yugabyte" in server_version.lower())
                    else "postgresql"
                )
                cur.execute(ddl)
                cur.execute("SELECT key, status FROM belief_state LIMIT 1 FOR UPDATE")
                cur.fetchall()
                for_update_ok = True
                cur.execute(
                    """
                    WITH RECURSIVE c(n) AS (
                        SELECT 1
                        UNION ALL
                        SELECT n + 1 FROM c WHERE n < 3
                    )
                    SELECT COUNT(*) FROM c
                    """
                )
                rec_row = cur.fetchone()
                with_recursive_ok = bool(rec_row and rec_row[0] == 3)
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    ORDER BY table_name
                    """
                )
                tables = [str(r[0]) for r in cur.fetchall()]
            conn.commit()
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return {
            "ok": select_ok and for_update_ok and with_recursive_ok,
            "capturedAt": captured_at,
            "engine": engine,
            "serverVersion": server_version,
            "select1": select_ok,
            "forUpdateOk": for_update_ok,
            "withRecursiveOk": with_recursive_ok,
            "schemaApplied": True,
            "tables": tables,
            "latencyMs": latency_ms,
            "error": None,
        }
    except Exception as exc:
        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        return {
            "ok": False,
            "capturedAt": captured_at,
            "engine": None,
            "serverVersion": None,
            "select1": False,
            "forUpdateOk": False,
            "withRecursiveOk": False,
            "schemaApplied": False,
            "tables": [],
            "latencyMs": latency_ms,
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
        }


async def run_pings(output_path: Path, targets: set[str]) -> int:
    load_dotenv(ROOT / ".env", override=False)
    if MAIN_ENV_PATH.is_file():
        load_dotenv(MAIN_ENV_PATH, override=False)
    os.environ.setdefault("MINIMAX_MODEL", PINNED_MINIMAX_MODEL)
    os.environ.setdefault("GEMINI_MODEL", PINNED_GEMINI_MODEL)
    timeout_ms = int(os.getenv("EXTERNAL_TIMEOUT_MS", "10000"))
    database_url = os.getenv("DATABASE_URL", "").strip()

    existing: dict[str, Any] = {}
    if output_path.is_file():
        try:
            existing = json.loads(output_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}

    existing["generatedAt"] = datetime.now(timezone.utc).isoformat()

    if "db" in targets:
        db_res = ping_database(database_url, DEFAULT_SCHEMA, timeout_s=timeout_ms / 1000.0)
        existing["db"] = db_res
        print(
            f"[db] ok={db_res['ok']} engine={db_res.get('engine')} "
            f"forUpdate={db_res.get('forUpdateOk')} withRecursive={db_res.get('withRecursiveOk')} "
            f"tables={len(db_res['tables'])} latencyMs={db_res['latencyMs']}"
        )

    llm = LLMClient(timeout_ms=timeout_ms)
    if "minimax" in targets:
        mm_key_meta = describe_key_prefix(os.getenv("MINIMAX_API_KEY", "").strip())
        mm_res = await llm.generate(
            "Reply with exactly one word: PONG",
            max_tokens=16,
            temperature=0.0,
            provider="minimax",
        )
        existing["minimax"] = {
            "ok": mm_res["ok"],
            "capturedAt": datetime.now(timezone.utc).isoformat(),
            "latencyMs": mm_res["latencyMs"],
            "requestedModel": llm.minimax_model,
            "model": mm_res["model"],
            "usage": mm_res["usage"],
            "keyPrefix": mm_key_meta["prefix"],
            "keyLength": mm_key_meta["length"],
            "error": mm_res["error"],
        }
        print(
            f"[minimax] ok={mm_res['ok']} requested={llm.minimax_model} model={mm_res['model']} "
            f"keyPrefix={mm_key_meta['prefix']!r} keyLength={mm_key_meta['length']} "
            f"usage={mm_res['usage']} latencyMs={mm_res['latencyMs']}"
        )

    if "gemini" in targets:
        gem_res = await llm.generate(
            "Reply with exactly one word: PONG",
            max_tokens=16,
            temperature=0.0,
            provider="gemini",
        )
        existing["gemini"] = {
            "ok": gem_res["ok"],
            "capturedAt": datetime.now(timezone.utc).isoformat(),
            "latencyMs": gem_res["latencyMs"],
            "requestedModel": llm.gemini_model,
            "model": gem_res["model"],
            "usage": gem_res["usage"],
            "error": gem_res["error"],
        }
        print(
            f"[gemini] ok={gem_res['ok']} model={gem_res['model']} "
            f"usage={gem_res['usage']} latencyMs={gem_res['latencyMs']} error={gem_res['error']}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output_path}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run CP1 DB + MiniMax + Gemini pings.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output JSON path.")
    parser.add_argument(
        "--only",
        action="append",
        choices=["db", "minimax", "gemini"],
        help="Run only selected ping target(s); defaults to all.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    selected = set(args.only) if args.only else {"db", "minimax", "gemini"}
    raise SystemExit(asyncio.run(run_pings(args.output, selected)))
