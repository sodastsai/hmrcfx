"""hmrc-fx-rates: typed, cached lookups of HMRC monthly customs exchange rates.

See CLAUDE.md for the design. Public surface is re-exported here so callers
write ``from hmrc_fx_rates import HMRCFxRatesClient``.
"""

from __future__ import annotations

from .exceptions import (
    HMRCFxRatesError,
    RateDataIntegrityError,
    RateDataNotAvailableError,
    UnknownCurrencyError,
)
from .models import MonthlyRates, RateEntry
from .sources import EARLIEST_AVAILABLE_MONTH

# Not implemented yet -- uncomment as each lands:
# from .client import HMRCFxRatesClient

__all__ = [
    "EARLIEST_AVAILABLE_MONTH",
    "HMRCFxRatesError",
    "MonthlyRates",
    "RateDataIntegrityError",
    "RateDataNotAvailableError",
    "RateEntry",
    "UnknownCurrencyError",
    # "HMRCFxRatesClient",
]
