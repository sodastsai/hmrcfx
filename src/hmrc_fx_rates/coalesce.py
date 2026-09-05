"""In-process request coalescing (single-flight).

Concurrent calls for the same key run the work function once; the rest wait
and receive the leader's result. Scope is one ``HMRCFxRatesClient`` instance
-- there is no cross-process locking (see CLAUDE.md).

Sync and async cannot share a wait primitive, so there are two classes with
the same ``run(key, factory)`` shape:

- :class:`ThreadSingleFlight` -- ``threading`` waiters.
- :class:`AsyncSingleFlight` -- ``asyncio`` waiters on one event loop.

Both drop the in-flight entry as soon as the leader finishes, whatever the
outcome: a success, a ``RateDataNotAvailableError`` (not cached, so the next
call should re-fetch), or a transient error. Callers waiting on a leader
that fails receive that same exception -- including ``CancelledError`` if the
leader's task is cancelled. They do not silently retry; the caller's next
call does.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable, Hashable
from typing import TypeVar

_T = TypeVar("_T")


class _Call:
    """Shared slot for one in-flight key: a done-signal plus result-or-exc."""

    __slots__ = ("done", "result", "exc")

    def __init__(self, done: threading.Event | asyncio.Event) -> None:
        self.done = done
        self.result: object = None
        self.exc: BaseException | None = None


class ThreadSingleFlight:
    """Single-flight for the synchronous path. Safe to share across threads."""

    def __init__(self) -> None:
        self._registry_lock = threading.Lock()
        self._calls: dict[Hashable, _Call] = {}

    def run(self, key: Hashable, factory: Callable[[], _T]) -> _T:
        with self._registry_lock:
            call = self._calls.get(key)
            is_leader = call is None
            if is_leader:
                call = _Call(threading.Event())
                self._calls[key] = call

        assert call is not None
        if not is_leader:
            call.done.wait()  # type: ignore[union-attr]
            return self._deliver(call)

        try:
            call.result = factory()
        except BaseException as exc:  # noqa: BLE001 - re-raised after signalling
            call.exc = exc
        finally:
            with self._registry_lock:
                self._calls.pop(key, None)
            call.done.set()  # type: ignore[union-attr]
        return self._deliver(call)

    @staticmethod
    def _deliver(call: _Call) -> _T:
        if call.exc is not None:
            raise call.exc
        return call.result  # type: ignore[return-value]


class AsyncSingleFlight:
    """Single-flight for the asyncio path. Bind one instance per event loop."""

    def __init__(self) -> None:
        self._calls: dict[Hashable, _Call] = {}

    async def run(
        self,
        key: Hashable,
        factory: Callable[[], Awaitable[_T]],
    ) -> _T:
        # The event loop is single-threaded, so this get/insert pair needs no
        # lock: there is no await between them.
        call = self._calls.get(key)
        if call is not None:
            await call.done.wait()  # type: ignore[union-attr]
            return self._deliver(call)

        call = _Call(asyncio.Event())
        self._calls[key] = call
        try:
            call.result = await factory()
        except BaseException as exc:  # noqa: BLE001 - re-raised after signalling
            call.exc = exc
        finally:
            self._calls.pop(key, None)
            call.done.set()  # type: ignore[union-attr]
        return self._deliver(call)

    @staticmethod
    def _deliver(call: _Call) -> _T:
        if call.exc is not None:
            raise call.exc
        return call.result  # type: ignore[return-value]
