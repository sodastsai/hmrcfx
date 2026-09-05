"""Exception hierarchy for :mod:`hmrc_fx_rates`.

Only the package's *own* error conditions live here. ``httpx``'s exceptions
(timeouts, connection errors) are left to propagate unwrapped -- wrapping them
would add no meaning. See the "Exceptions" section in CLAUDE.md.
"""

from __future__ import annotations


class HMRCFxRatesError(Exception):
    """Base class for every error raised by this package."""


class RateDataNotAvailableError(HMRCFxRatesError):
    """HMRC has no published data for the requested month.

    Either the month is not published yet, or it predates the archive. The
    trade-tariff API signals this with HTTP 404; the legacy host signals it
    with an HTTP 301 redirect to ``www.gov.uk``. Never cached -- a later call
    retries the network.
    """

    def __init__(self, year: int, month: int) -> None:
        self.year = year
        self.month = month
        super().__init__(f"No HMRC exchange-rate data published for {year}-{month:02d}")


class UnknownCurrencyError(HMRCFxRatesError, KeyError):
    """A currency code is not present in a given month's data.

    Also subclasses :class:`KeyError` so ``rates[code]``-style access and this
    lookup raise a compatible type. Currency coverage varies by era, so this
    is an expected outcome for older months, not necessarily a bug.
    """

    def __init__(self, code: str) -> None:
        self.code = code
        message = f"No rate for currency code {code!r} this month"
        # KeyError.__str__ would repr its argument; route through the base so the
        # message reads plainly.
        HMRCFxRatesError.__init__(self, message)


class RateDataIntegrityError(HMRCFxRatesError):
    """HMRC's published data is internally inconsistent.

    Raised when the served ``Period`` does not match the requested
    ``(year, month)``, or when the same currency carries differing rates
    across its country rows within one month. This feeds tax math, so such a
    divergence fails loud rather than picking a value. See "Collision policy"
    in CLAUDE.md.
    """
