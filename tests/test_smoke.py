"""Scaffolding smoke tests: package imports, exception wiring, source routing.

No HTTP / parsing / cache / coalesce logic exists yet -- those get their own
suites as they land.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

import hmrc_fx_rates
from hmrc_fx_rates.exceptions import (
    HMRCFxRatesError,
    RateDataIntegrityError,
    RateDataNotAvailableError,
    UnknownCurrencyError,
)
from hmrc_fx_rates.sources import EARLIEST_AVAILABLE_MONTH, resolve_source


def test_public_reexports_resolve() -> None:
    for name in hmrc_fx_rates.__all__:
        assert getattr(hmrc_fx_rates, name) is not None


class TestExceptionHierarchy:
    def test_all_derive_from_base(self) -> None:
        for exc in (
            RateDataNotAvailableError,
            UnknownCurrencyError,
            RateDataIntegrityError,
        ):
            assert issubclass(exc, HMRCFxRatesError)

    def test_unknown_currency_is_also_keyerror(self) -> None:
        assert issubclass(UnknownCurrencyError, KeyError)

    def test_not_available_carries_year_month(self) -> None:
        exc = RateDataNotAvailableError(2017, 9)
        assert (exc.year, exc.month) == (2017, 9)
        assert "2017-09" in str(exc)

    def test_unknown_currency_carries_code(self) -> None:
        exc = UnknownCurrencyError("ZWL")
        assert exc.code == "ZWL"
        assert "ZWL" in str(exc)


class TestResolveSource:
    def test_earliest_constant(self) -> None:
        assert EARLIEST_AVAILABLE_MONTH == (2015, 2)

    def test_pre_2021_routes_to_legacy(self) -> None:
        src = resolve_source(2017, 9)
        assert src.url.endswith("/exrates-monthly-0917.xml")
        assert "www.hmrc.gov.uk" in src.url
        assert src.missing_on_redirect is True

    def test_zero_pads_legacy_month_and_year(self) -> None:
        # Dec 2020 -> 1220, single-digit month/year both padded.
        assert resolve_source(2020, 12).url.endswith("/exrates-monthly-1220.xml")
        assert resolve_source(2015, 2).url.endswith("/exrates-monthly-0215.xml")

    def test_2021_01_boundary_routes_to_api(self) -> None:
        src = resolve_source(2021, 1)
        assert src.url.endswith("/monthly_xml_2021-1.xml")
        assert "trade-tariff.service.gov.uk" in src.url
        assert src.missing_on_redirect is False

    def test_api_month_is_not_zero_padded(self) -> None:
        assert resolve_source(2026, 6).url.endswith("/monthly_xml_2026-6.xml")

    def test_below_archive_floor_raises_not_available(self) -> None:
        with pytest.raises(RateDataNotAvailableError):
            resolve_source(2015, 1)

    def test_nonsense_month_raises_value_error(self) -> None:
        with pytest.raises(ValueError):
            resolve_source(2020, 13)
        with pytest.raises(ValueError):
            resolve_source(2020, 0)


class TestFixtures:
    def test_legacy_fixture_is_real_rate_xml(self, legacy_xml_2017_09: bytes) -> None:
        root = ET.fromstring(legacy_xml_2017_09)
        assert root.tag == "exchangeRateMonthList"
        assert root.get("Period") == "01/Sep/2017 to 30/Sep/2017"
        assert len(root.findall("exchangeRate")) > 100

    def test_api_fixture_is_real_rate_xml(self, api_xml_2026_06: bytes) -> None:
        root = ET.fromstring(api_xml_2026_06)
        assert root.tag == "exchangeRateMonthList"
        assert root.get("Period") == "01/Jun/2026 to 30/Jun/2026"
        assert len(root.findall("exchangeRate")) > 100


async def test_asyncio_plugin_is_wired() -> None:
    """Guards that pytest-asyncio auto mode is active -- a bare async def runs."""
    assert True
