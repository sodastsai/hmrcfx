"""In-process request coalescing (single-flight).

Not implemented yet. Planned shape (see "Concurrency" in CLAUDE.md):

- Scope is in-process, per ``HMRCFxRatesClient`` instance. Concurrent lookups
  for the same month make one HTTP call; the rest wait, then re-read the byte
  cache. No cross-process locking.
- Key = ``(year, month)``. Coalescing is per key -- different months never
  block each other.
- Sync and async cannot share a lock primitive, so there are two small
  helpers:

  - ``ThreadSingleFlight`` -- a per-key ``threading.Lock`` registry.
  - ``AsyncSingleFlight`` -- a per-key in-flight ``asyncio.Task`` / future map.

  Both expose a ``run(key, factory)`` that returns the leader's result to
  every caller.
- Drop the in-flight entry on *any* resolution -- success, a
  ``RateDataNotAvailableError`` (not persisted, so the next call retries), or
  a transient ``httpx`` error (so one failure doesn't poison the key).
"""

from __future__ import annotations
