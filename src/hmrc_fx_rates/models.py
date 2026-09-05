"""``MonthlyRates`` -- one month of HMRC customs exchange rates.

The model is a dumb container: :mod:`hmrc_fx_rates.parsing` does the folding
and all integrity checks, then hands finished data here. See "Public API
shape" in CLAUDE.md.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from .exceptions import UnknownCurrencyError


@dataclass(frozen=True, slots=True)
class RateEntry:
    """One raw ``<exchangeRate>`` row.

    Kept as opaque metadata -- the primary interface is
    :attr:`MonthlyRates.rates`, keyed by currency code. ``country_code`` is
    HMRC's own code, **not** ISO (see CLAUDE.md); don't key on it.
    """

    country_name: str
    country_code: str
    currency_name: str
    currency_code: str
    rate: Decimal


@dataclass(frozen=True, slots=True)
class MonthlyRates:
    """Rates for one calendar month, keyed by currency code.

    ``period_start`` / ``period_end`` come from the XML ``Period`` attribute.
    ``rates`` is read-only; use :meth:`rate_for` for a checked lookup.
    ``entries`` keeps every raw row (including the per-country duplicates that
    were folded into ``rates``).
    """

    period_start: date
    period_end: date
    rates: Mapping[str, Decimal]
    entries: tuple[RateEntry, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.rates, MappingProxyType):
            # Freeze the mapping so a caller can't mutate shared rate data.
            object.__setattr__(self, "rates", MappingProxyType(dict(self.rates)))

    def rate_for(self, currency_code: str) -> Decimal:
        """Return the rate for ``currency_code`` (GBP -> that currency).

        Raises :class:`UnknownCurrencyError` if the code is not in this
        month's data. Named ``rate_for``, not ``get``, so it doesn't look
        like ``dict.get`` (which would return ``None`` on a miss).
        """
        try:
            return self.rates[currency_code]
        except KeyError:
            raise UnknownCurrencyError(currency_code) from None
