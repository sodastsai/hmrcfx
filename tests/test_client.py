"""HMRCFxRatesClient tests -- HTTP mocked with respx, no live calls."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx

import hmrc_fx_rates
from hmrc_fx_rates import HMRCFxRatesClient
from hmrc_fx_rates.exceptions import RateDataNotAvailableError

API_2026_06 = (
    "https://www.trade-tariff.service.gov.uk"
    "/api/v2/exchange_rates/files/monthly_xml_2026-6.xml"
)
API_2027_01 = (
    "https://www.trade-tariff.service.gov.uk"
    "/api/v2/exchange_rates/files/monthly_xml_2027-1.xml"
)
LEGACY_2017_09 = (
    "https://www.hmrc.gov.uk/softwaredevelopers/rates/exrates-monthly-0917.xml"
)


@pytest.fixture
def client() -> Iterator[HMRCFxRatesClient]:
    """A caching-disabled client, closed on teardown."""
    with HMRCFxRatesClient(cache_dir=None) as instance:
        yield instance


@pytest.fixture
def api_body(api_xml_2026_06: bytes) -> bytes:
    return api_xml_2026_06


@pytest.fixture
def legacy_body(legacy_xml_2017_09: bytes) -> bytes:
    return legacy_xml_2017_09


class TestHappyPath:
    @respx.mock
    def test_sync_by_year_month_hits_api(
        self, client: HMRCFxRatesClient, api_body: bytes
    ) -> None:
        route = respx.get(API_2026_06).mock(
            return_value=httpx.Response(200, content=api_body)
        )
        rates = client.get_monthly_rates(2026, 6)
        assert route.call_count == 1
        assert rates.period_start == date(2026, 6, 1)
        assert rates.rate_for("USD") == Decimal("1.3399")

    @respx.mock
    def test_sync_pre_2021_hits_legacy(
        self, client: HMRCFxRatesClient, legacy_body: bytes
    ) -> None:
        route = respx.get(LEGACY_2017_09).mock(
            return_value=httpx.Response(200, content=legacy_body)
        )
        rates = client.get_monthly_rates(2017, 9)
        assert route.call_count == 1
        assert rates.rate_for("EUR") == Decimal("1.0829")

    @respx.mock
    @pytest.mark.parametrize("arg", [date(2026, 6, 15), datetime(2026, 6, 30, 23, 59)])
    def test_sync_accepts_date_and_datetime(
        self, client: HMRCFxRatesClient, api_body: bytes, arg: date
    ) -> None:
        respx.get(API_2026_06).mock(return_value=httpx.Response(200, content=api_body))
        rates = client.get_monthly_rates(arg)
        assert rates.period_start == date(2026, 6, 1)

    @respx.mock
    async def test_async_matches_sync(self, api_body: bytes) -> None:
        respx.get(API_2026_06).mock(return_value=httpx.Response(200, content=api_body))
        async with HMRCFxRatesClient(cache_dir=None) as client:
            rates = await client.aget_monthly_rates(2026, 6)
        assert rates.rate_for("USD") == Decimal("1.3399")


class TestArgumentValidation:
    def test_int_without_month_is_type_error(self, client: HMRCFxRatesClient) -> None:
        with pytest.raises(TypeError, match="month .int. is required"):
            client.get_monthly_rates(2026)

    def test_date_plus_month_is_type_error(self, client: HMRCFxRatesClient) -> None:
        with pytest.raises(TypeError, match="not both"):
            client.get_monthly_rates(date(2026, 6, 1), 6)

    def test_wrong_type_is_type_error(self, client: HMRCFxRatesClient) -> None:
        with pytest.raises(TypeError):
            client.get_monthly_rates("2026-06")  # type: ignore[arg-type]

    def test_bool_is_rejected_as_year(self, client: HMRCFxRatesClient) -> None:
        with pytest.raises(TypeError):
            # bool type-checks (an int subclass); the runtime guard rejects it.
            client.get_monthly_rates(True, 6)

    @respx.mock
    def test_bad_month_is_value_error_without_network(
        self, client: HMRCFxRatesClient
    ) -> None:
        route = respx.route()
        with pytest.raises(ValueError, match="month must be 1..12"):
            client.get_monthly_rates(2026, 13)
        assert route.call_count == 0

    @respx.mock
    def test_before_archive_is_not_available_without_network(
        self, client: HMRCFxRatesClient
    ) -> None:
        route = respx.route()
        with pytest.raises(RateDataNotAvailableError):
            client.get_monthly_rates(2015, 1)
        assert route.call_count == 0


class TestNotAvailable:
    @respx.mock
    def test_api_404(self, client: HMRCFxRatesClient) -> None:
        respx.get(API_2027_01).mock(return_value=httpx.Response(404))
        with pytest.raises(RateDataNotAvailableError) as excinfo:
            client.get_monthly_rates(2027, 1)
        assert (excinfo.value.year, excinfo.value.month) == (2027, 1)

    @respx.mock
    def test_legacy_301_is_not_followed(self, client: HMRCFxRatesClient) -> None:
        route = respx.get(LEGACY_2017_09).mock(
            return_value=httpx.Response(
                301, headers={"Location": "https://www.gov.uk/nope"}
            )
        )
        gov_uk = respx.get("https://www.gov.uk/nope").mock(
            return_value=httpx.Response(404)
        )
        with pytest.raises(RateDataNotAvailableError):
            client.get_monthly_rates(2017, 9)
        assert route.call_count == 1
        assert not gov_uk.called

    @respx.mock
    def test_server_error_propagates_unwrapped(self, client: HMRCFxRatesClient) -> None:
        respx.get(API_2026_06).mock(return_value=httpx.Response(503))
        with pytest.raises(httpx.HTTPStatusError):
            client.get_monthly_rates(2026, 6)


class TestCaching:
    @respx.mock
    def test_second_call_served_from_disk_cache(
        self, api_body: bytes, tmp_path: Path
    ) -> None:
        route = respx.get(API_2026_06).mock(
            return_value=httpx.Response(200, content=api_body)
        )
        with HMRCFxRatesClient(cache_dir=tmp_path) as client:
            client.get_monthly_rates(2026, 6)
            client.get_monthly_rates(2026, 6)
        assert route.call_count == 1
        assert (tmp_path / "2026-6.xml").read_bytes() == api_body

    @respx.mock
    def test_fresh_client_reuses_existing_cache_file(
        self, api_body: bytes, tmp_path: Path
    ) -> None:
        route = respx.get(API_2026_06).mock(
            return_value=httpx.Response(200, content=api_body)
        )
        with HMRCFxRatesClient(cache_dir=tmp_path) as first:
            first.get_monthly_rates(2026, 6)
        with HMRCFxRatesClient(cache_dir=tmp_path) as second:
            second.get_monthly_rates(2026, 6)
        assert route.call_count == 1

    @respx.mock
    def test_cache_disabled_always_refetches(
        self, client: HMRCFxRatesClient, api_body: bytes
    ) -> None:
        route = respx.get(API_2026_06).mock(
            return_value=httpx.Response(200, content=api_body)
        )
        client.get_monthly_rates(2026, 6)
        client.get_monthly_rates(2026, 6)
        assert route.call_count == 2

    @respx.mock
    def test_404_is_not_cached(self, tmp_path: Path) -> None:
        route = respx.get(API_2027_01).mock(return_value=httpx.Response(404))
        with HMRCFxRatesClient(cache_dir=tmp_path) as client:
            for _ in range(2):
                with pytest.raises(RateDataNotAvailableError):
                    client.get_monthly_rates(2027, 1)
        assert route.call_count == 2
        assert list(tmp_path.iterdir()) == []


class TestCoalescing:
    @respx.mock
    def test_sync_concurrent_calls_make_one_request(
        self, client: HMRCFxRatesClient, api_body: bytes
    ) -> None:
        def slow(_request: httpx.Request) -> httpx.Response:
            time.sleep(0.1)
            return httpx.Response(200, content=api_body)

        route = respx.get(API_2026_06).mock(side_effect=slow)
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(client.get_monthly_rates, 2026, 6) for _ in range(6)]
            results = [f.result(timeout=3) for f in futures]
        assert route.call_count == 1
        assert all(r.rate_for("USD") == Decimal("1.3399") for r in results)

    @respx.mock
    async def test_async_concurrent_calls_make_one_request(
        self, api_body: bytes
    ) -> None:
        async def slow(_request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0.05)
            return httpx.Response(200, content=api_body)

        route = respx.get(API_2026_06).mock(side_effect=slow)
        async with HMRCFxRatesClient(cache_dir=None) as client:
            results = await asyncio.gather(
                *(client.aget_monthly_rates(2026, 6) for _ in range(6))
            )
        assert route.call_count == 1
        assert all(r.rate_for("USD") == Decimal("1.3399") for r in results)


class TestModuleLevelFunctions:
    @respx.mock
    def test_get_monthly_rates(self, api_body: bytes) -> None:
        respx.get(API_2026_06).mock(return_value=httpx.Response(200, content=api_body))
        rates = hmrc_fx_rates.get_monthly_rates(2026, 6, cache_dir=None)
        assert rates.rate_for("USD") == Decimal("1.3399")

    @respx.mock
    def test_get_monthly_rates_accepts_date(self, api_body: bytes) -> None:
        respx.get(API_2026_06).mock(return_value=httpx.Response(200, content=api_body))
        rates = hmrc_fx_rates.get_monthly_rates(date(2026, 6, 9), cache_dir=None)
        assert rates.period_start == date(2026, 6, 1)

    @respx.mock
    async def test_aget_monthly_rates(self, api_body: bytes) -> None:
        respx.get(API_2026_06).mock(return_value=httpx.Response(200, content=api_body))
        rates = await hmrc_fx_rates.aget_monthly_rates(2026, 6, cache_dir=None)
        assert rates.rate_for("USD") == Decimal("1.3399")

    @respx.mock
    def test_uses_shared_disk_cache_across_calls(
        self, api_body: bytes, tmp_path: Path
    ) -> None:
        route = respx.get(API_2026_06).mock(
            return_value=httpx.Response(200, content=api_body)
        )
        hmrc_fx_rates.get_monthly_rates(2026, 6, cache_dir=tmp_path)
        hmrc_fx_rates.get_monthly_rates(2026, 6, cache_dir=tmp_path)
        assert route.call_count == 1  # second call hits the on-disk cache
