"""XML parsing -- one parser for both sources.

Not implemented yet. Both endpoints emit the same schema (verified live):

    <exchangeRateMonthList Period="01/Jun/2026 to 30/Jun/2026">
      <exchangeRate>
        <countryName>...</countryName>
        <countryCode>...</countryCode>    <!-- opaque, NOT ISO -->
        <currencyName>...</currencyName>
        <currencyCode>...</currencyCode>   <!-- the key; repeats across rows -->
        <rateNew>...</rateNew>
      </exchangeRate>
    </exchangeRateMonthList>

Notes for the implementation:

- ``Period`` is ``DD/Mon/YYYY to DD/Mon/YYYY``. ``%b`` is locale-dependent --
  use an explicit month-name map, not ``strptime("%d/%b/%Y")``.
- Parse ``rateNew`` straight into ``Decimal`` (never ``float``).
- Legacy files omit ``encoding="UTF-8"`` from the XML declaration;
  ``xml.etree.ElementTree`` handles that fine.
"""

from __future__ import annotations
