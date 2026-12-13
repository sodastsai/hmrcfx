"""Live tests against real HMRC endpoints.

Deselected by default (``addopts = -m 'not live'``). Run with ``pytest -m
live``; CI runs them on a schedule to catch endpoint or schema drift, not
on every push.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from hmrc_fx_rates import HMRCFxRatesClient, get_monthly_rates
from hmrc_fx_rates.exceptions import RateDataNotAvailableError

pytestmark = pytest.mark.live


def test_legacy_source_still_serves_2017_09(tmp_path: Path) -> None:
    with HMRCFxRatesClient(cache_dir=tmp_path) as client:
        rates = client.get_monthly_rates(2017, 9)
    assert rates.period_start == date(2017, 9, 1)
    assert rates.rate_for("USD") == Decimal("1.2795")
    assert rates.rate_for("XOF") > 0  # 8-country fold still consistent


def test_api_source_serves_a_recent_month_via_date_arg(tmp_path: Path) -> None:
    with HMRCFxRatesClient(cache_dir=tmp_path) as client:
        rates = client.get_monthly_rates(date(2025, 3, 15))
    assert rates.period_start == date(2025, 3, 1)
    assert rates.rate_for("USD") > 0
    assert rates.rate_for("EUR") > 0


def test_far_future_month_is_not_available() -> None:
    with pytest.raises(RateDataNotAvailableError):
        get_monthly_rates(2099, 1, cache_dir=None)


async def test_async_path_against_api() -> None:
    async with HMRCFxRatesClient(cache_dir=None) as client:
        rates = await client.aget_monthly_rates(2024, 12)
    assert rates.period_start == date(2024, 12, 1)
    assert rates.rate_for("USD") > 0
