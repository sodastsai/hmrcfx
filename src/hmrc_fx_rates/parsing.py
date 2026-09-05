"""Parse an HMRC monthly-rates XML document into :class:`MonthlyRates`.

One parser for both sources -- their schema is identical (see CLAUDE.md).
Every inconsistency in HMRC's own data is raised as
:class:`RateDataIntegrityError`: this feeds tax math, so nothing is guessed
or silently dropped.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal, InvalidOperation

from .exceptions import RateDataIntegrityError
from .models import MonthlyRates, RateEntry

_ROOT_TAG = "exchangeRateMonthList"
_ENTRY_TAG = "exchangeRate"
_ENTRY_FIELDS = (
    "countryName",
    "countryCode",
    "currencyName",
    "currencyCode",
    "rateNew",
)

# Period uses English month abbreviations. strptime("%b") is locale-dependent,
# so map explicitly (see CLAUDE.md).
_MONTH_ABBR = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}  # fmt: skip


def parse_monthly_rates(
    xml_bytes: bytes,
    *,
    expected_year: int,
    expected_month: int,
) -> MonthlyRates:
    """Parse ``xml_bytes`` for the month ``(expected_year, expected_month)``.

    ``expected_*`` is the month the caller asked HMRC for; a served ``Period``
    for any other month raises :class:`RateDataIntegrityError` rather than
    returning data for the wrong month.
    """
    tag = f"{expected_year}-{expected_month:02d}"

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise RateDataIntegrityError(
            f"{tag}: HMRC response is not valid XML: {exc}"
        ) from exc

    if root.tag != _ROOT_TAG:
        raise RateDataIntegrityError(f"{tag}: unexpected root element {root.tag!r}")

    period_start, period_end = _parse_period(root.get("Period"), tag)
    if (period_start.year, period_start.month) != (expected_year, expected_month):
        raise RateDataIntegrityError(
            f"{tag}: requested this month but HMRC served Period {root.get('Period')!r}"
        )

    entries: list[RateEntry] = []
    rates: dict[str, Decimal] = {}
    for element in root.findall(_ENTRY_TAG):
        entry = _parse_entry(element, tag)
        entries.append(entry)
        _fold_rate(rates, entry, tag)

    if not entries:
        raise RateDataIntegrityError(f"{tag}: no <{_ENTRY_TAG}> rows")

    return MonthlyRates(
        period_start=period_start,
        period_end=period_end,
        rates=rates,
        entries=tuple(entries),
    )


def _parse_period(period: str | None, tag: str) -> tuple[date, date]:
    """``"01/Sep/2017 to 30/Sep/2017"`` -> ``(date(2017, 9, 1), date(2017, 9, 30))``."""
    if not period:
        raise RateDataIntegrityError(f"{tag}: missing Period attribute")
    try:
        start_text, end_text = period.split(" to ")
        return _parse_dmy(start_text.strip()), _parse_dmy(end_text.strip())
    except (ValueError, KeyError) as exc:
        raise RateDataIntegrityError(f"{tag}: unparseable Period {period!r}") from exc


def _parse_dmy(text: str) -> date:
    """``"01/Sep/2017"`` -> ``date(2017, 9, 1)``. Raises on a bad month name."""
    day, month_abbr, year = text.split("/")
    return date(int(year), _MONTH_ABBR[month_abbr], int(day))


def _parse_entry(element: ET.Element, tag: str) -> RateEntry:
    values: dict[str, str] = {}
    for field in _ENTRY_FIELDS:
        text = element.findtext(field)
        if text is None or not text.strip():
            raise RateDataIntegrityError(
                f"{tag}: <{_ENTRY_TAG}> missing or empty <{field}>"
            )
        values[field] = text.strip()

    try:
        rate = Decimal(values["rateNew"])
    except InvalidOperation as exc:
        raise RateDataIntegrityError(
            f"{tag}: non-numeric rateNew {values['rateNew']!r} "
            f"for {values['currencyCode']}"
        ) from exc
    if not rate.is_finite() or rate <= 0:
        raise RateDataIntegrityError(
            f"{tag}: implausible rate {rate} for {values['currencyCode']}"
        )

    return RateEntry(
        country_name=values["countryName"],
        country_code=values["countryCode"],
        currency_name=values["currencyName"],
        currency_code=values["currencyCode"],
        rate=rate,
    )


def _fold_rate(rates: dict[str, Decimal], entry: RateEntry, tag: str) -> None:
    """Merge one row into ``rates``, asserting agreement on any repeat.

    Comparison is on ``Decimal`` -- ``Decimal("1.605") == Decimal("1.6050")``
    is ``True``, and trailing-zero form differs across sources (see CLAUDE.md).
    """
    existing = rates.get(entry.currency_code)
    if existing is None:
        rates[entry.currency_code] = entry.rate
    elif existing != entry.rate:
        raise RateDataIntegrityError(
            f"{tag}: currency {entry.currency_code} has divergent rates "
            f"{existing} and {entry.rate}"
        )
