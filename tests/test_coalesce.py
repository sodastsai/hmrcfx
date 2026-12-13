"""Single-flight coalescing tests, sync and async."""

from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from hmrc_fx_rates.coalesce import AsyncSingleFlight, ThreadSingleFlight


class Boom(Exception):
    pass


class TestThreadSingleFlight:
    def test_single_call_returns_result(self) -> None:
        sf = ThreadSingleFlight()
        assert sf.run(("k",), lambda: 42) == 42

    def test_concurrent_same_key_runs_factory_once(self) -> None:
        sf = ThreadSingleFlight()
        calls = 0
        entered_factory = threading.Event()
        may_finish = threading.Event()

        def factory() -> str:
            nonlocal calls
            calls += 1
            entered_factory.set()
            may_finish.wait(timeout=2)
            return "shared"

        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(sf.run, (2026, 6), factory) for _ in range(8)]
            assert entered_factory.wait(timeout=2)
            time.sleep(0.05)  # let the other 7 reach run() and become waiters
            may_finish.set()
            results = [f.result(timeout=2) for f in futures]

        assert calls == 1
        assert results == ["shared"] * 8

    def test_different_keys_run_in_parallel(self) -> None:
        sf = ThreadSingleFlight()
        both_inside = threading.Barrier(2, timeout=2)

        def factory() -> str:
            both_inside.wait()  # raises BrokenBarrierError if they serialised
            return "ok"

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(sf.run, ("a",), factory)
            f2 = pool.submit(sf.run, ("b",), factory)
            assert f1.result(timeout=2) == "ok"
            assert f2.result(timeout=2) == "ok"

    def test_waiters_receive_leader_exception(self) -> None:
        sf = ThreadSingleFlight()
        entered = threading.Event()
        may_finish = threading.Event()

        def factory() -> str:
            entered.set()
            may_finish.wait(timeout=2)
            raise Boom("leader failed")

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(sf.run, ("k",), factory) for _ in range(4)]
            assert entered.wait(timeout=2)
            time.sleep(0.05)
            may_finish.set()
            for f in futures:
                with pytest.raises(Boom, match="leader failed"):
                    f.result(timeout=2)

    def test_entry_cleared_after_success(self) -> None:
        sf = ThreadSingleFlight()
        calls = 0

        def factory() -> int:
            nonlocal calls
            calls += 1
            return calls

        assert sf.run(("k",), factory) == 1
        assert sf.run(("k",), factory) == 2  # re-run, not a stale cached call

    def test_entry_cleared_after_failure(self) -> None:
        sf = ThreadSingleFlight()
        calls = 0

        def factory() -> str:
            nonlocal calls
            calls += 1
            raise Boom

        for _ in range(2):
            with pytest.raises(Boom):
                sf.run(("k",), factory)
        assert calls == 2


class TestAsyncSingleFlight:
    async def test_single_call_returns_result(self) -> None:
        sf = AsyncSingleFlight()

        async def factory() -> int:
            return 42

        assert await sf.run(("k",), factory) == 42

    async def test_concurrent_same_key_runs_factory_once(self) -> None:
        sf = AsyncSingleFlight()
        calls = 0

        async def factory() -> str:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.02)
            return "shared"

        results = await asyncio.gather(*(sf.run((2026, 6), factory) for _ in range(8)))
        assert calls == 1
        assert results == ["shared"] * 8

    async def test_different_keys_run_concurrently(self) -> None:
        sf = AsyncSingleFlight()
        calls = 0

        async def factory() -> str:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.02)
            return "ok"

        await asyncio.gather(*(sf.run((k,), factory) for k in range(5)))
        assert calls == 5

    async def test_waiters_receive_leader_exception(self) -> None:
        sf = AsyncSingleFlight()

        async def factory() -> str:
            await asyncio.sleep(0.02)
            raise Boom("leader failed")

        results = await asyncio.gather(
            *(sf.run(("k",), factory) for _ in range(4)),
            return_exceptions=True,
        )
        assert all(isinstance(r, Boom) for r in results)

    async def test_entry_cleared_after_success(self) -> None:
        sf = AsyncSingleFlight()
        calls = 0

        async def factory() -> int:
            nonlocal calls
            calls += 1
            return calls

        assert await sf.run(("k",), factory) == 1
        assert await sf.run(("k",), factory) == 2

    async def test_entry_cleared_after_failure(self) -> None:
        sf = AsyncSingleFlight()
        calls = 0

        async def factory() -> str:
            nonlocal calls
            calls += 1
            raise Boom

        for _ in range(2):
            with pytest.raises(Boom):
                await sf.run(("k",), factory)
        assert calls == 2
