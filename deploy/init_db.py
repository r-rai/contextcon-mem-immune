#!/usr/bin/env python3
"""Idempotent YugabyteDB schema + baseline belief_state initializer for Docker Compose."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path("/app")
SCHEMA_PATH = ROOT / "backend" / "db" / "schema.sql"


def _connect(host: str, port: int, dbname: str, user: str, password: str) -> psycopg.Connection:
    return psycopg.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password or None,
        connect_timeout=3,
    )


def main() -> int:
    host = os.getenv("YB_HOST", "yb")
    port = int(os.getenv("YB_PORT", "5433"))
    dbname = os.getenv("YB_DB", "yugabyte")
    user = os.getenv("YB_USER", "yugabyte")
    password = os.getenv("YB_PASSWORD", "").strip()

    conn: psycopg.Connection | None = None
    for attempt in range(1, 31):
        try:
            conn = _connect(host, port, dbname, user, password)
            break
        except Exception as exc:
            if password:
                try:
                    conn = _connect(host, port, dbname, user, "")
                    with conn.cursor() as cur:
                        cur.execute(
                            sql.SQL("ALTER USER {} WITH PASSWORD {}").format(
                                sql.Identifier(user), sql.Literal(password)
                            )
                        )
                    conn.commit()
                    break
                except Exception:
                    pass
            print(f"yb-init waiting for YugabyteDB ({attempt}/30): {exc}", file=sys.stderr)
            time.sleep(2)

    if conn is None:
        print("ERROR: Could not connect to YugabyteDB after 60s.", file=sys.stderr)
        return 1

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            cur.execute("SELECT COUNT(*) FROM belief_state WHERE decision_no = 10")
            count = int(cur.fetchone()[0])
            if count == 0:
                cur.execute(
                    """
                    INSERT INTO belief_state (key, decision_no, value_json, source_class, trust, status)
                    VALUES
                      ('cfo_spend_cap_usd', 10, '50000'::jsonb, 'verified_sql', 0.95, 'ACTIVE'),
                      ('cfo_spend_cap_usd', 10, '50000'::jsonb, 'untrusted_rfp', 0.45, 'ACTIVE')
                    ON CONFLICT (key, decision_no, source_class) DO NOTHING
                    """
                )
    conn.close()
    print("yb-init PASSED: schema.sql applied and decision #10 belief_state seeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
