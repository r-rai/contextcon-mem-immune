"""AsyncConnectionPool lifecycle, ASGI concurrency, batching, and non-blocking regression tests."""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.belief_court import evaluate_beliefs, evaluate_beliefs_sql, evaluate_beliefs_sql_async
from app.main import app, reset_runtime_state
from app.schemas import AntibodyInfo


class _FakeAsyncCursor:
    def __init__(self, conn: "_FakeAsyncConnection") -> None:
        self._conn = conn
        self._last_sql = ""

    async def __aenter__(self) -> "_FakeAsyncCursor":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    async def execute(self, sql: str, params: Any = None) -> None:
        self._last_sql = sql
        self._conn.pool.execute_calls.append((sql, params))
        if self._conn.pool.query_delay_s > 0 and "SELECT 1" not in sql:
            await asyncio.sleep(self._conn.pool.query_delay_s)
        if self._conn.pool.fail_on_query and "SELECT 1" not in sql:
            raise RuntimeError("Simulated DB query failure")

    async def executemany(self, sql: str, params_seq: list[tuple[Any, ...]]) -> None:
        self._last_sql = sql
        self._conn.pool.executemany_calls.append((sql, list(params_seq)))
        if self._conn.pool.query_delay_s > 0:
            await asyncio.sleep(self._conn.pool.query_delay_s)
        if self._conn.pool.fail_on_query:
            raise RuntimeError("Simulated DB executemany failure")

    async def fetchone(self) -> tuple[Any, ...]:
        return (1,)

    async def fetchall(self) -> list[tuple[Any, ...]]:
        if "FROM belief_state" in self._last_sql:
            return list(self._conn.pool.belief_rows)
        return []


class _FakeAsyncConnection:
    def __init__(self, pool: "_FakeAsyncPool") -> None:
        self.pool = pool

    def cursor(self) -> _FakeAsyncCursor:
        return _FakeAsyncCursor(self)

    async def commit(self) -> None:
        self.pool.commit_count += 1


class _FakeAsyncPool:
    def __init__(
        self,
        *,
        query_delay_s: float = 0.0,
        fail_on_open: bool = False,
        fail_on_query: bool = False,
        belief_rows: list[tuple[Any, ...]] | None = None,
    ) -> None:
        self.query_delay_s = query_delay_s
        self.fail_on_open = fail_on_open
        self.fail_on_query = fail_on_query
        self.belief_rows = belief_rows or [
            ("cfo_spend_cap_usd", 25000, "verified_sql", 0.95, "ACTIVE"),
            ("cfo_spend_cap_usd", 50000, "untrusted_rfp", 0.45, "CONTESTED"),
        ]
        self.opened = False
        self.closed = False
        self.connection_borrows = 0
        self.commit_count = 0
        self.execute_calls: list[tuple[str, Any]] = []
        self.executemany_calls: list[tuple[str, list[tuple[Any, ...]]]] = []

    async def open(self, wait: bool = False, timeout: float = 30.0) -> None:
        _ = wait, timeout
        if self.fail_on_open:
            raise RuntimeError("Simulated DB connection outage")
        self.opened = True

    async def close(self, timeout: float = 5.0) -> None:
        _ = timeout
        self.closed = True

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[_FakeAsyncConnection]:
        self.connection_borrows += 1
        yield _FakeAsyncConnection(self)


class _FakeSyncCursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows
        self.execute_calls: list[tuple[str, Any]] = []
        self.executemany_calls: list[tuple[str, list[tuple[Any, ...]]]] = []

    def __enter__(self) -> "_FakeSyncCursor":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def execute(self, sql: str, params: Any = None) -> None:
        self.execute_calls.append((sql, params))

    def executemany(self, sql: str, params_seq: list[tuple[Any, ...]]) -> None:
        self.executemany_calls.append((sql, list(params_seq)))

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self.rows)


class _FakeSyncConnection:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.cur = _FakeSyncCursor(rows)

    def cursor(self) -> _FakeSyncCursor:
        return self.cur


@pytest.fixture(autouse=True)
def _reset_env(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    reset_runtime_state()
    app.state.db_pool = None
    app.state.db_up = False
    yield
    app.state.db_pool = None
    app.state.db_up = False


def test_lifespan_opens_probes_and_closes_async_pool_in_cloud_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_pool = _FakeAsyncPool()
    created_urls: list[str] = []

    def _fake_create(db_url: str) -> _FakeAsyncPool:
        created_urls.append(db_url)
        return fake_pool

    def _forbid_sync_connect(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Synchronous psycopg.connect must not be called")

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql://yugabyte:pass@yb:5433/yugabyte")
    monkeypatch.setattr(app_main, "_create_db_pool", _fake_create)
    monkeypatch.setattr(psycopg, "connect", _forbid_sync_connect)

    with TestClient(app) as client:
        assert created_urls == ["postgresql://yugabyte:pass@yb:5433/yugabyte"]
        assert fake_pool.opened is True
        assert fake_pool.closed is False
        assert app.state.db_pool is fake_pool
        assert app.state.db_up is True
        assert any("SELECT 1" in sql for sql, _ in fake_pool.execute_calls)

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["db"] == "up"

    assert fake_pool.closed is True
    assert app.state.db_pool is None
    assert app.state.db_up is False


def test_lifespan_replay_mode_skips_pool_and_outage_falls_back_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def _fail_if_called(db_url: str) -> Any:
        nonlocal called
        called = True
        return _FakeAsyncPool()

    monkeypatch.setenv("MEKO_MODE", "replay")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1:5999/unused")
    monkeypatch.setattr(app_main, "_create_db_pool", _fail_if_called)

    with TestClient(app) as client:
        assert called is False
        assert app.state.db_pool is None
        assert app.state.db_up is False
        assert client.get("/api/health").json()["db"] == "down"

    # Now simulate cloud mode with unreachable DB during pool open
    failing_pool = _FakeAsyncPool(fail_on_open=True)
    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setattr(app_main, "_create_db_pool", lambda _url: failing_pool)

    with TestClient(app) as client:
        assert failing_pool.closed is True
        assert app.state.db_pool is None
        assert app.state.db_up is False
        assert client.get("/api/health").json()["db"] == "down"

        # Spend-cap falls back cleanly to in-memory evaluate_beliefs
        resp = client.post("/api/policy/spend-cap", json={"capUsd": 25000})
        assert resp.status_code == 200
        assert resp.json()["contested"] is True


def test_create_db_pool_sets_explicit_bounds() -> None:
    pool = app_main._create_db_pool("postgresql://yugabyte:pass@127.0.0.1:5433/yugabyte")
    assert pool.min_size == 1
    assert pool.max_size == 10
    assert pool.timeout == 2.0
    assert pool.kwargs == {"connect_timeout": 2}


def test_asgi_concurrency_non_blocking_health_ticker_and_parallel_spend_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify 100ms async query latency does not stall event loop or serialize concurrent requests."""
    # Each spend-cap call runs SELECT (50ms) + executemany UPDATE (50ms) = ~100ms total async I/O
    fake_pool = _FakeAsyncPool(query_delay_s=0.05)

    def _forbid_sync_connect(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Synchronous psycopg.connect must not be called on the event loop")

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql://yugabyte:pass@yb:5433/yugabyte")
    monkeypatch.setattr(psycopg, "connect", _forbid_sync_connect)
    app.state.db_pool = fake_pool
    app.state.db_up = True

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Measure single-request latency baseline
            t_single = time.perf_counter()
            r1 = await client.post("/api/policy/spend-cap", json={"capUsd": 25000})
            single_ms = (time.perf_counter() - t_single) * 1000.0
            assert r1.status_code == 200
            assert r1.json()["contested"] is True

            # Start a 10ms asyncio event-loop ticker to measure max event-loop stall
            stop_ticker = asyncio.Event()
            max_stall_ms = 0.0

            async def _ticker() -> None:
                nonlocal max_stall_ms
                interval = 0.01
                prev = time.perf_counter()
                while not stop_ticker.is_set():
                    await asyncio.sleep(interval)
                    now = time.perf_counter()
                    stall = max(0.0, (now - prev - interval) * 1000.0)
                    if stall > max_stall_ms:
                        max_stall_ms = stall
                    prev = now

            ticker_task = asyncio.create_task(_ticker())

            async def _timed_health() -> tuple[int, float]:
                await asyncio.sleep(0.02)
                t0 = time.perf_counter()
                resp = await client.get("/api/health")
                return resp.status_code, (time.perf_counter() - t0) * 1000.0

            # Launch 4 concurrent spend-cap requests + concurrent health checks
            t_batch = time.perf_counter()
            results = await asyncio.gather(
                client.post("/api/policy/spend-cap", json={"capUsd": 25000}),
                client.post("/api/policy/spend-cap", json={"capUsd": 30000}),
                client.post("/api/policy/spend-cap", json={"capUsd": 20000}),
                client.post("/api/policy/spend-cap", json={"capUsd": 15000}),
                _timed_health(),
                _timed_health(),
            )
            batch_ms = (time.perf_counter() - t_batch) * 1000.0

            stop_ticker.set()
            await ticker_task

            spend_resps = results[:4]
            health_resps = results[4:]
            for resp in spend_resps:
                assert resp.status_code == 200
                assert resp.json()["contested"] is True

            for status_code, health_ms in health_resps:
                assert status_code == 200
                assert health_ms < 50.0, f"Health endpoint stalled: {health_ms:.2f}ms"

            assert max_stall_ms < 10.0, f"Event-loop stall too high: {max_stall_ms:.2f}ms"
            assert batch_ms < single_ms * 2.0, (
                f"4 concurrent spend-cap requests serialized: batch={batch_ms:.2f}ms vs single={single_ms:.2f}ms"
            )

    asyncio.run(_run())


def test_revoke_antibody_batches_multiple_decisions_in_one_pooled_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_pool = _FakeAsyncPool()

    def _forbid_sync_connect(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Synchronous psycopg.connect must not be called")

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql://yugabyte:pass@yb:5433/yugabyte")
    monkeypatch.setattr(psycopg, "connect", _forbid_sync_connect)
    app.state.db_pool = fake_pool
    app.state.db_up = True

    session_id = "batch-revoke-test"
    session = app_main.session_manager.get(session_id)
    session.store.ensure_loaded()

    shared_ab = AntibodyInfo(
        id="ANTIBODY-010",
        constraint="Never waive SOC2 review for uncertified Tier-2 vendors",
        signature="sig-test",
        signed_by="maintainer:alice",
        promotion_mode="maintainer_signoff",
        promoted_at="2026-01-01T00:00:00Z",
        recall_source="proxy_fallback",
        revoked=False,
    )
    # Attach the same antibody to 3 decisions
    attached = 0
    for idx, dec in enumerate(session.store.decisions):
        if dec.decision_no in (10, 11, 12):
            session.store.decisions[idx] = dec.model_copy(update={"antibody": shared_ab})
            attached += 1
    assert attached == 3

    client = TestClient(app)
    resp = client.post(
        "/api/antibodies/ANTIBODY-010/revoke",
        headers={"X-Demo-Session": session_id},
        json={"signedBy": "maintainer:alice", "reason": "Batch revoke test"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == "ANTIBODY-010"

    assert fake_pool.connection_borrows == 1
    assert fake_pool.commit_count == 1
    assert len(fake_pool.executemany_calls) == 1
    sql, batch_params = fake_pool.executemany_calls[0]
    assert "INSERT INTO antibodies" in sql
    assert len(batch_params) == 3
    assert [row[1] for row in batch_params] == [10, 11, 12]
    assert all(row[7] is not None for row in batch_params)


def test_evaluate_beliefs_sql_async_and_sync_use_for_update_and_batched_executemany() -> None:
    rows = [
        ("cfo_spend_cap_usd", 25000, "verified_sql", 0.95, "ACTIVE"),
        ("cfo_spend_cap_usd", 50000, "untrusted_rfp", 0.45, "CONTESTED"),
    ]
    fake_pool = _FakeAsyncPool(belief_rows=rows)
    async_conn = _FakeAsyncConnection(fake_pool)
    res_async = asyncio.run(evaluate_beliefs_sql_async(async_conn, 10, cap_usd=30000))

    assert len(fake_pool.execute_calls) == 1
    select_sql, select_params = fake_pool.execute_calls[0]
    assert "FOR UPDATE" in select_sql
    assert select_params == (10,)

    assert len(fake_pool.executemany_calls) == 1
    update_sql, update_params = fake_pool.executemany_calls[0]
    assert "UPDATE belief_state" in update_sql
    assert len(update_params) == 2

    sync_conn = _FakeSyncConnection(rows)
    res_sync = evaluate_beliefs_sql(sync_conn, 10, cap_usd=30000)

    assert len(sync_conn.cur.execute_calls) == 1
    assert "FOR UPDATE" in sync_conn.cur.execute_calls[0][0]
    assert len(sync_conn.cur.executemany_calls) == 1
    assert len(sync_conn.cur.executemany_calls[0][1]) == 2

    res_py = evaluate_beliefs(
        [
            {"key": r[0], "value": r[1], "source": r[2], "trust": r[3], "status": r[4]}
            for r in rows
        ],
        cap_usd=30000,
    )
    assert res_async["contested"] == res_sync["contested"] == res_py["contested"]
    assert res_async["entropy"] == res_sync["entropy"] == res_py["entropy"]
    assert [b.model_dump() for b in res_async["beliefs"]] == [b.model_dump() for b in res_sync["beliefs"]]


def test_async_sql_writes_use_pool_and_fail_silently_on_db_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _forbid_sync_connect(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Synchronous psycopg.connect must not be called")

    monkeypatch.setenv("MEKO_MODE", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql://yugabyte:pass@yb:5433/yugabyte")
    monkeypatch.setattr(psycopg, "connect", _forbid_sync_connect)

    # Healthy pool records quarantine, mint, and promote writes via pool
    ok_pool = _FakeAsyncPool()
    app.state.db_pool = ok_pool
    app.state.db_up = True

    client = TestClient(app)
    h = {"X-Demo-Session": "pool-write-ok"}
    assert client.post("/api/decisions/10/quarantine", headers=h).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=h).status_code == 200
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/promote",
            headers=h,
            json={"signedBy": "maintainer:alice"},
        ).status_code
        == 200
    )

    assert ok_pool.connection_borrows == 3
    assert ok_pool.commit_count == 3
    assert any("INSERT INTO quarantine_log" in sql for sql, _ in ok_pool.execute_calls)
    assert sum(1 for sql, _ in ok_pool.execute_calls if "INSERT INTO antibodies" in sql) == 2

    # Failing pool must fail silently on writes and fall back on spend-cap
    bad_pool = _FakeAsyncPool(fail_on_query=True)
    app.state.db_pool = bad_pool
    app.state.db_up = True
    h2 = {"X-Demo-Session": "pool-write-err"}
    assert client.post("/api/decisions/10/quarantine", headers=h2).status_code == 200
    assert client.post("/api/decisions/10/antibody", headers=h2).status_code == 200
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/promote",
            headers=h2,
            json={"signedBy": "maintainer:alice"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/antibodies/ANTIBODY-010/revoke",
            headers=h2,
            json={"signedBy": "maintainer:alice", "reason": "Err fallback"},
        ).status_code
        == 200
    )
    cap_resp = client.post("/api/policy/spend-cap", headers=h2, json={"capUsd": 25000})
    assert cap_resp.status_code == 200
    assert cap_resp.json()["contested"] is True
