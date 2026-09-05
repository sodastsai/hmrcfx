"""hmrc-fx-rates: typed, cached lookups of HMRC monthly customs exchange rates.

See CLAUDE.md for the design. Public surface is re-exported here so callers
write ``from hmrc_fx_rates import HMRCFxRatesClient``.
"""

from __future__ import annotations

from .client import HMRCFxRatesClient, aget_monthly_rates, get_monthly_rates
from .exceptions import (
    HMRCFxRatesError,
    RateDataIntegrityError,
    RateDataNotAvailableError,
    UnknownCurrencyError,
)
from .models import MonthlyRates, RateEntry
from .sources import EARLIEST_AVAILABLE_MONTH

__all__ = [
    "EARLIEST_AVAILABLE_MONTH",
    "HMRCFxRatesClient",
    "HMRCFxRatesError",
    "MonthlyRates",
    "RateDataIntegrityError",
    "RateDataNotAvailableError",
    "RateEntry",
    "UnknownCurrencyError",
    "aget_monthly_rates",
    "get_monthly_rates",
]
