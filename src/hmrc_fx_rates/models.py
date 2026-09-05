"""``MonthlyRates`` -- one month of rates, keyed by currency code.

Not implemented yet. Planned shape (see "Public API shape" in CLAUDE.md):

- ``period_start: date`` / ``period_end: date`` parsed from the ``Period``
  attribute; a mismatch against the requested ``(year, month)`` raises
  ``RateDataIntegrityError``.
- ``rates: dict[str, Decimal]`` keyed by ``currencyCode``. Multiple
  ``<exchangeRate>`` rows per currency are folded by asserting equality on
  ``Decimal`` (never the raw string -- trailing zeros differ across
  sources); disagreement raises ``RateDataIntegrityError``.
- ``rate_for(currency_code) -> Decimal`` -- raises ``UnknownCurrencyError``
  if absent. Named ``rate_for``, not ``get``, to avoid shadowing
  ``dict.get`` semantics.
- Rates are always ``Decimal``, never ``float`` -- this feeds tax math.
"""

from __future__ import annotations
