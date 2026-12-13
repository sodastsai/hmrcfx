# hmrc-fx-rates

Typed, cached lookups of HMRC's published **monthly customs exchange rates**,
by `(year, month)` or by `date` / `datetime`.

Source data: <https://www.trade-tariff.service.gov.uk/exchange_rates/monthly>
(2021-01 onward) and the legacy `www.hmrc.gov.uk` archive (2015-02 to
2023-10). The client routes to the right one by month; callers don't choose.

> **Status: functionally complete, not released.** Fetching, parsing,
> caching and in-process request coalescing all work, with a mocked
> (`respx`) unit suite plus `@pytest.mark.live` tests run weekly in CI
> against real HMRC. Consumed as a git dependency, not published to PyPI.
> See `CLAUDE.md` for the design.

## API

```python
from datetime import date

from hmrc_fx_rates import HMRCFxRatesClient

# Reuse a client for repeated lookups: connection pooling + per-month
# request coalescing (concurrent calls for one month => one HTTP call).
with HMRCFxRatesClient() as client:
    rates = client.get_monthly_rates(2026, 6)
    rates = client.get_monthly_rates(date(2026, 6, 15))  # day ignored

async with HMRCFxRatesClient() as client:
    rates = await client.aget_monthly_rates(2026, 6)

rates.rate_for("USD")   # Decimal, raises UnknownCurrencyError on a miss
rates.period_start      # date
```

For a one-off, skip the client:

```python
import hmrc_fx_rates

rates = hmrc_fx_rates.get_monthly_rates(2026, 6)
rates = await hmrc_fx_rates.aget_monthly_rates(2026, 6)
```

Rates are always `Decimal` — this is meant to feed tax calculations.

### Caching

Successful responses are cached forever (HMRC rates never change once
published); a 404 is never cached. Directory: explicit `cache_dir=` →
`HMRC_FX_CACHE_DIR` → `$XDG_CACHE_HOME/hmrc_fx_rates` →
`~/.cache/hmrc_fx_rates`. Pass `cache_dir=None` to disable.

## Development

```sh
pip install -e '.[dev]'
pytest            # mocked unit suite
pytest -m live    # hits real HMRC
ruff check . && ruff format --check .
mypy              # strict, src/ only
```

CI (GitHub Actions): `ci.yml` runs ruff, mypy and pytest on 3.12 and 3.13 for every
push/PR; `live.yml` runs the live tests weekly and on manual dispatch.

## Naming

`hmrc_fx_rates` is a placeholder but fine to keep — the package is a git
dependency of the CGT calculator, not a PyPI release, so the name needn't be
globally unique.
