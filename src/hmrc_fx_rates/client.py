"""``HMRCFxRatesClient`` -- sync + async, one class.

Not implemented yet. Planned shape (see "Public API shape" in CLAUDE.md):

    client = HMRCFxRatesClient(cache_dir=...)      # cache_dir resolved per Caching

    rates = client.get_monthly_rates(2026, 6)              # sync
    rates = client.get_monthly_rates(date(2026, 6, 15))    # date/datetime, day ignored

    async with HMRCFxRatesClient() as client:
        rates = await client.aget_monthly_rates(2026, 6)   # async

- One class; ``get_monthly_rates`` and ``aget_monthly_rates`` share cache,
  parsing, routing and coalescing -- only the httpx call (``Client`` vs
  ``AsyncClient``) forks.
- Month argument accepts ``(int, int)``, ``date``, or ``datetime`` via plain
  ``isinstance`` checks (not ``singledispatchmethod``).
- Source URL comes from ``sources.resolve_source``; when
  ``missing_on_redirect`` is set, fetch with ``follow_redirects=False`` and
  treat any non-200 as ``RateDataNotAvailableError``.
"""

from __future__ import annotations
