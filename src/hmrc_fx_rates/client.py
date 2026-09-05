"""``HMRCFxRatesClient`` -- sync + async lookups of one month's rates.

The two method families share everything except the HTTP call: month
normalisation, source routing, the byte cache, XML parsing, and per-month
request coalescing. Only ``_fetch_sync`` / ``_fetch_async`` differ.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from .cache import UNSET, CacheBackend, _Unset, build_cache_backend, cache_key
from .coalesce import AsyncSingleFlight, ThreadSingleFlight
from .exceptions import RateDataNotAvailableError
from .models import MonthlyRates
from .parsing import parse_monthly_rates
from .sources import ResolvedSource, resolve_source

_DEFAULT_TIMEOUT = 10.0
_USER_AGENT = "hmrc-fx-rates (Python; monthly customs exchange rates)"


def _normalize_month_arg(
    year_or_date: int | date,
    month: int | None,
) -> tuple[int, int]:
    """Accept ``(year, month)`` or a ``date`` / ``datetime`` (day ignored)."""
    # datetime is a subclass of date, so this covers both; .year / .month
    # read the same on each.
    if isinstance(year_or_date, date):
        if month is not None:
            raise TypeError("pass either a date/datetime or (year, month), not both")
        return year_or_date.year, year_or_date.month
    if isinstance(year_or_date, int) and not isinstance(year_or_date, bool):
        if not isinstance(month, int) or isinstance(month, bool):
            raise TypeError("month (int) is required when the first argument is a year")
        return year_or_date, month
    raise TypeError(
        "expected (year: int, month: int) or a date/datetime, got "
        f"{type(year_or_date).__name__}"
    )


class HMRCFxRatesClient:
    """Fetches HMRC monthly customs exchange rates, cached and coalesced.

    Use as a context manager (``with`` or ``async with``) so the underlying
    httpx client is closed, or call :meth:`close` / :meth:`aclose`.
    """

    def __init__(
        self,
        *,
        cache_dir: str | Path | None | _Unset = UNSET,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        self._cache: CacheBackend = build_cache_backend(cache_dir)
        self._timeout = timeout
        self._sync_flight = ThreadSingleFlight()
        self._async_flight = AsyncSingleFlight()
        self._sync_client: httpx.Client | None = None
        self._async_client: httpx.AsyncClient | None = None

    # -- sync -------------------------------------------------------------

    def get_monthly_rates(
        self,
        year_or_date: int | date,
        month: int | None = None,
    ) -> MonthlyRates:
        year, month = _normalize_month_arg(year_or_date, month)
        source = resolve_source(year, month)
        return self._sync_flight.run(
            (year, month),
            lambda: self._load_sync(source, year, month),
        )

    def _load_sync(self, source: ResolvedSource, year: int, month: int) -> MonthlyRates:
        key = cache_key(year, month)
        cached = self._cache.get(key)
        if cached is not None:
            return parse_monthly_rates(cached, expected_year=year, expected_month=month)
        xml = self._fetch_sync(source, year, month)
        self._cache.set(key, xml)
        return parse_monthly_rates(xml, expected_year=year, expected_month=month)

    def _fetch_sync(self, source: ResolvedSource, year: int, month: int) -> bytes:
        if self._sync_client is None:
            self._sync_client = httpx.Client(
                timeout=self._timeout, headers={"User-Agent": _USER_AGENT}
            )
        response = self._sync_client.get(
            source.url, follow_redirects=not source.missing_on_redirect
        )
        return _content_or_not_available(response, source, year, month)

    def __enter__(self) -> HMRCFxRatesClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self._sync_client is not None:
            self._sync_client.close()
            self._sync_client = None

    # -- async ----------------------------------------------------------

    async def aget_monthly_rates(
        self,
        year_or_date: int | date,
        month: int | None = None,
    ) -> MonthlyRates:
        year, month = _normalize_month_arg(year_or_date, month)
        source = resolve_source(year, month)
        return await self._async_flight.run(
            (year, month),
            lambda: self._load_async(source, year, month),
        )

    async def _load_async(
        self, source: ResolvedSource, year: int, month: int
    ) -> MonthlyRates:
        key = cache_key(year, month)
        cached = self._cache.get(key)  # ~35 KB sync read; see CLAUDE.md
        if cached is not None:
            return parse_monthly_rates(cached, expected_year=year, expected_month=month)
        xml = await self._fetch_async(source, year, month)
        self._cache.set(key, xml)
        return parse_monthly_rates(xml, expected_year=year, expected_month=month)

    async def _fetch_async(
        self, source: ResolvedSource, year: int, month: int
    ) -> bytes:
        if self._async_client is None:
            self._async_client = httpx.AsyncClient(
                timeout=self._timeout, headers={"User-Agent": _USER_AGENT}
            )
        response = await self._async_client.get(
            source.url, follow_redirects=not source.missing_on_redirect
        )
        return _content_or_not_available(response, source, year, month)

    async def __aenter__(self) -> HMRCFxRatesClient:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._async_client is not None:
            await self._async_client.aclose()
            self._async_client = None


def _content_or_not_available(
    response: httpx.Response,
    source: ResolvedSource,
    year: int,
    month: int,
) -> bytes:
    """Response body, or :class:`RateDataNotAvailableError` for a 'no data' reply.

    'No data' is a 404 from the API, or (with redirects not followed) a 3xx
    from the legacy host. Any other error status raises through httpx's own
    ``HTTPStatusError`` -- the package only wraps what it gives meaning to.
    """
    if source.missing_on_redirect and response.is_redirect:
        raise RateDataNotAvailableError(year, month)
    if response.status_code == httpx.codes.NOT_FOUND:
        raise RateDataNotAvailableError(year, month)
    response.raise_for_status()
    return response.content


def get_monthly_rates(
    year_or_date: int | date,
    month: int | None = None,
    *,
    cache_dir: str | Path | None | _Unset = UNSET,
    timeout: float = _DEFAULT_TIMEOUT,
) -> MonthlyRates:
    """One-off sync lookup via a throwaway client.

    For more than a couple of calls, build one :class:`HMRCFxRatesClient` and
    reuse it -- this helper shares neither a connection pool nor the
    in-process request coalescing between calls.
    """
    with HMRCFxRatesClient(cache_dir=cache_dir, timeout=timeout) as client:
        return client.get_monthly_rates(year_or_date, month)


async def aget_monthly_rates(
    year_or_date: int | date,
    month: int | None = None,
    *,
    cache_dir: str | Path | None | _Unset = UNSET,
    timeout: float = _DEFAULT_TIMEOUT,
) -> MonthlyRates:
    """One-off async lookup via a throwaway client. See :func:`get_monthly_rates`."""
    async with HMRCFxRatesClient(cache_dir=cache_dir, timeout=timeout) as client:
        return await client.aget_monthly_rates(year_or_date, month)
