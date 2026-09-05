"""Which HMRC endpoint serves a given month, and the URL for it.

Two endpoints publish the same monthly-customs-rates data over different date
ranges (see the "Two sources" table in CLAUDE.md). Callers of the public API
never choose; :func:`resolve_source` picks from ``(year, month)`` alone.

Ranges and boundaries here were probed live with ``curl`` on 2026-09-05 by
walking each archive until its edge. Re-probe before widening them.
"""

from __future__ import annotations

from dataclasses import dataclass

from .exceptions import RateDataNotAvailableError

# Legacy archive floor: exrates-monthly-0115.xml (Jan 2015) is dead, 0215 is
# live. Also the lower bound for (year, month) input validation.
EARLIEST_AVAILABLE_MONTH: tuple[int, int] = (2015, 2)

# First month the trade-tariff API serves. At/after this we use the API even
# though the legacy archive still overlaps through 2023-10 -- the API is the
# maintained endpoint with cleaner failure semantics.
_API_FIRST_MONTH: tuple[int, int] = (2021, 1)

_TRADE_TARIFF_URL = (
    "https://www.trade-tariff.service.gov.uk"
    "/api/v2/exchange_rates/files/monthly_xml_{year}-{month}.xml"
)
_LEGACY_URL = (
    "https://www.hmrc.gov.uk/softwaredevelopers/rates"
    "/exrates-monthly-{month:02d}{yy:02d}.xml"
)


@dataclass(frozen=True, slots=True)
class ResolvedSource:
    """Where to fetch one month from, and how that source signals 'no data'."""

    url: str
    # Legacy host answers an out-of-range month with a 301 to www.gov.uk
    # rather than a 404. When True, fetch with follow_redirects=False and
    # treat any non-200 as RateDataNotAvailableError -- do not follow.
    missing_on_redirect: bool


def resolve_source(year: int, month: int) -> ResolvedSource:
    """Return the endpoint for ``(year, month)``.

    Raises :class:`ValueError` for a nonsensical month, and
    :class:`RateDataNotAvailableError` for a month earlier than any archive --
    that needs no network round-trip to answer.
    """
    if not 1 <= month <= 12:
        raise ValueError(f"month must be 1..12, got {month}")

    if (year, month) < EARLIEST_AVAILABLE_MONTH:
        raise RateDataNotAvailableError(year, month)

    if (year, month) >= _API_FIRST_MONTH:
        return ResolvedSource(
            url=_TRADE_TARIFF_URL.format(year=year, month=month),
            missing_on_redirect=False,
        )

    return ResolvedSource(
        url=_LEGACY_URL.format(month=month, yy=year % 100),
        missing_on_redirect=True,
    )
