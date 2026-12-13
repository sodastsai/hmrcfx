"""Parser tests against the committed real fixtures + hand-built bad XML.

The bad-XML cases are written inline on purpose: they exercise error paths
that no real HMRC file should ever hit, so there's nothing to capture.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from hmrc_fx_rates.exceptions import RateDataIntegrityError, UnknownCurrencyError
from hmrc_fx_rates.parsing import parse_monthly_rates


class TestRealFixtures:
    def test_legacy_2017_09(self, legacy_xml_2017_09: bytes) -> None:
        rates = parse_monthly_rates(
            legacy_xml_2017_09, expected_year=2017, expected_month=9
        )
        assert rates.period_start == date(2017, 9, 1)
        assert rates.period_end == date(2017, 9, 30)
        assert rates.rate_for("USD") == Decimal("1.2795")
        assert rates.rate_for("EUR") == Decimal("1.0829")
        assert len(rates.entries) == 167

    def test_api_2026_06(self, api_xml_2026_06: bytes) -> None:
        rates = parse_monthly_rates(
            api_xml_2026_06, expected_year=2026, expected_month=6
        )
        assert rates.period_start == date(2026, 6, 1)
        assert rates.period_end == date(2026, 6, 30)
        assert rates.rate_for("USD") == Decimal("1.3399")
        assert len(rates.entries) == 163

    def test_xof_folds_eight_country_rows_to_one_rate(
        self, legacy_xml_2017_09: bytes
    ) -> None:
        rates = parse_monthly_rates(
            legacy_xml_2017_09, expected_year=2017, expected_month=9
        )
        xof_rows = [e for e in rates.entries if e.currency_code == "XOF"]
        assert len(xof_rows) == 8
        assert {e.rate for e in xof_rows} == {Decimal("710.36")}
        assert rates.rate_for("XOF") == Decimal("710.36")

    def test_rates_mapping_is_read_only(self, api_xml_2026_06: bytes) -> None:
        rates = parse_monthly_rates(
            api_xml_2026_06, expected_year=2026, expected_month=6
        )
        with pytest.raises(TypeError):
            rates.rates["USD"] = Decimal("1")  # type: ignore[index]  # on purpose

    def test_rate_for_unknown_currency_raises(self, api_xml_2026_06: bytes) -> None:
        rates = parse_monthly_rates(
            api_xml_2026_06, expected_year=2026, expected_month=6
        )
        with pytest.raises(UnknownCurrencyError):
            rates.rate_for("ZZZ")


class TestPeriodMismatch:
    def test_wrong_month_raises(self, legacy_xml_2017_09: bytes) -> None:
        with pytest.raises(RateDataIntegrityError, match="served Period"):
            parse_monthly_rates(
                legacy_xml_2017_09, expected_year=2017, expected_month=10
            )

    def test_wrong_year_raises(self, legacy_xml_2017_09: bytes) -> None:
        with pytest.raises(RateDataIntegrityError):
            parse_monthly_rates(
                legacy_xml_2017_09, expected_year=2018, expected_month=9
            )


def _doc(period: str, rows: str) -> bytes:
    return (
        f'<?xml version="1.0"?>\n'
        f'<exchangeRateMonthList Period="{period}">{rows}</exchangeRateMonthList>'
    ).encode()


def _row(country: str, code: str, rate: str, *, currency: str = "Dollar") -> str:
    return (
        "<exchangeRate>"
        f"<countryName>{country}</countryName>"
        f"<countryCode>{country[:2].upper()}</countryCode>"
        f"<currencyName>{currency}</currencyName>"
        f"<currencyCode>{code}</currencyCode>"
        f"<rateNew>{rate}</rateNew>"
        "</exchangeRate>"
    )


_GOOD_PERIOD = "01/Jun/2026 to 30/Jun/2026"


class TestMalformedInput:
    def test_not_xml(self) -> None:
        with pytest.raises(RateDataIntegrityError, match="not valid XML"):
            parse_monthly_rates(b"<nope", expected_year=2026, expected_month=6)

    def test_wrong_root_element(self) -> None:
        bad = b'<?xml version="1.0"?><rates Period="x"></rates>'
        with pytest.raises(RateDataIntegrityError, match="root element"):
            parse_monthly_rates(bad, expected_year=2026, expected_month=6)

    def test_missing_period(self) -> None:
        bad = b'<?xml version="1.0"?><exchangeRateMonthList/>'
        with pytest.raises(RateDataIntegrityError, match="missing Period"):
            parse_monthly_rates(bad, expected_year=2026, expected_month=6)

    def test_unparseable_period_month_name(self) -> None:
        bad = _doc("01/Xxx/2026 to 30/Xxx/2026", _row("Foo", "USD", "1.3"))
        with pytest.raises(RateDataIntegrityError, match="unparseable Period"):
            parse_monthly_rates(bad, expected_year=2026, expected_month=6)

    def test_no_rows(self) -> None:
        with pytest.raises(RateDataIntegrityError, match="no <exchangeRate>"):
            parse_monthly_rates(
                _doc(_GOOD_PERIOD, ""), expected_year=2026, expected_month=6
            )

    def test_row_missing_field(self) -> None:
        bad = _doc(
            _GOOD_PERIOD,
            "<exchangeRate><currencyCode>USD</currencyCode>"
            "<rateNew>1.3</rateNew></exchangeRate>",
        )
        with pytest.raises(RateDataIntegrityError, match="missing or empty"):
            parse_monthly_rates(bad, expected_year=2026, expected_month=6)

    def test_non_numeric_rate(self) -> None:
        bad = _doc(_GOOD_PERIOD, _row("Foo", "USD", "n/a"))
        with pytest.raises(RateDataIntegrityError, match="non-numeric rateNew"):
            parse_monthly_rates(bad, expected_year=2026, expected_month=6)

    @pytest.mark.parametrize("bad_rate", ["0", "-1.5", "NaN", "Infinity"])
    def test_implausible_rate(self, bad_rate: str) -> None:
        bad = _doc(_GOOD_PERIOD, _row("Foo", "USD", bad_rate))
        with pytest.raises(RateDataIntegrityError, match="implausible rate"):
            parse_monthly_rates(bad, expected_year=2026, expected_month=6)


class TestCollisionFold:
    def test_equal_rows_fold_ignoring_trailing_zeros(self) -> None:
        doc = _doc(
            _GOOD_PERIOD,
            _row("Benin", "XOF", "710.36") + _row("Togo", "XOF", "710.3600"),
        )
        rates = parse_monthly_rates(doc, expected_year=2026, expected_month=6)
        assert rates.rate_for("XOF") == Decimal("710.36")
        assert len(rates.entries) == 2

    def test_divergent_rows_raise(self) -> None:
        doc = _doc(
            _GOOD_PERIOD,
            _row("Benin", "XOF", "710.36") + _row("Togo", "XOF", "999.99"),
        )
        with pytest.raises(RateDataIntegrityError, match="divergent rates"):
            parse_monthly_rates(doc, expected_year=2026, expected_month=6)
