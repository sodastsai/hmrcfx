# hmrc-fx-rates

Typed, cached lookups of HMRC's published **monthly customs exchange rates**,
by `(year, month)` or by `date` / `datetime`.

Source data: <https://www.trade-tariff.service.gov.uk/exchange_rates/monthly>
(2021-01 onward) and the legacy `www.hmrc.gov.uk` archive (2015-02 to
2023-10). The client routes to the right one by month; callers don't choose.

> **Status: functionally complete, not released.** Fetching, parsing,
> caching and in-process request coalescing all work, exercised by a mocked
> test suite (`respx`). Not published anywhere yet; no live smoke test in
> CI. See `CLAUDE.md` for the design.

## API

```python
from datetime import date

from hmrc_fx_rates import HMRCFxRatesClient

client = HMRCFxRatesClient()

rates = client.get_monthly_rates(2026, 6)
rates = client.get_monthly_rates(date(2026, 6, 15))  # day ignored

async with HMRCFxRatesClient() as client:
    rates = await client.aget_monthly_rates(2026, 6)
```

Rates are always `Decimal` — this is meant to feed tax calculations.

## Development

```sh
pip install -e '.[dev]'
pytest
ruff check
```

## Naming

`hmrc_fx_rates` is a placeholder. Rename before this becomes a path/git
dependency of the CGT calculator if a different name is wanted; packaging
(PyPI vs path dependency) is still undecided.
