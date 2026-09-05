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
from .sources import EARLIEST_AVAILABLE_MONTH

# Not implemented yet -- uncomment as each lands:
# from .client import HMRCFxRatesClient
# from .models import MonthlyRates

__all__ = [
    "EARLIEST_AVAILABLE_MONTH",
    "HMRCFxRatesError",
    "RateDataIntegrityError",
    "RateDataNotAvailableError",
    "UnknownCurrencyError",
    # "HMRCFxRatesClient",
    # "MonthlyRates",
]
