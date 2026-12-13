# hmrc-fx-rates — Project Context for Claude Code

> Project-specific context only. General communication/workflow/debugging
> conventions come from the global `~/.claude/CLAUDE.md` — this file doesn’t
> repeat those.

## What this is

A small, pure-ish Python library that fetches HMRC’s published **monthly
customs exchange rates** and exposes them as typed, cached lookups by
`(year, month)` or by `date`/`datetime`.

Source: <https://www.trade-tariff.service.gov.uk/exchange_rates/monthly>

Primary (future) consumer: the UK CGT calculator side project, which needs
the official HMRC rate for a given transaction month to convert US/other
currency amounts to GBP. This package is being built standalone first.

**Non-goals**: not a general currency converter, not handling HMRC’s
*average* or *spot* rate endpoints (different URLs/use cases) — monthly
customs rates only.

**Status (2026-09-05)**: fully implemented and green. All modules below
exist; mocked unit suite + weekly live tests; GitHub Actions CI passing on
3.12/3.13. Remaining work is the CGT-calculator integration, not this
package. Much of this doc is written in design/imperative voice — treat it
as the rationale record, and read the code + git log for current state.

## Data source — verified details

- HMRC publishes one set of rates per calendar month, on the penultimate
  Thursday of the *preceding* month. Rates apply to the following calendar
  month and don’t change retroactively once published.

### Two sources, routed by month

There are **two** HMRC endpoints for the same monthly-customs-rates data,
covering different date ranges. The client picks one internally from the
requested `(year, month)`; callers never choose a source.

| Source | URL pattern | Verified range | “Not available” signal |
|---|---|---|---|
| **Trade-tariff API** (current) | `https://www.trade-tariff.service.gov.uk/api/v2/exchange_rates/files/monthly_xml_{year}-{month}.xml` | **2021-01 → present** | clean HTTP `404` |
| **Legacy** (archive) | `https://www.hmrc.gov.uk/softwaredevelopers/rates/exrates-monthly-{MM}{YY}.xml` | **2015-02 → 2023-10** | HTTP `301` → `www.gov.uk/...` → `404` |

- **Routing rule**: `(year, month) >= (2021, 1)` → trade-tariff API; earlier
  → legacy. Cutoff is the API’s first month, not the legacy end — the API is
  the maintained endpoint with cleaner failure semantics, so prefer it
  wherever it has data. Overlap (2021-01 → 2023-10) is API-served.
- **Trade-tariff URL**: year + non-zero-padded month, e.g. June 2026 →
  `monthly_xml_2026-6.xml`. Server **normalises** zero-padding:
  `monthly_xml_2026-06.xml` returns the same valid XML (verified live
  2026-06-15). Don’t assert padding is rejected — it isn’t. The sibling
  `monthly_csv_{year}-{month}.csv` exists but is not used (see XML-only
  standing decision below).
- **Legacy URL**: zero-padded 2-digit month + 2-digit year, e.g. Sep 2017 →
  `exrates-monthly-0917.xml`. Host is case-insensitive on the extension
  (`.xml` == `.XML`). A month outside the legacy range returns `301` to
  `www.gov.uk`, which then `404`s — fetch legacy with
  `follow_redirects=False` and treat any non-200 (i.e. the `301`) as
  “not available”, do **not** follow into `www.gov.uk`.
- **`EARLIEST_AVAILABLE_MONTH = (2015, 2)`.** `exrates-monthly-0115.xml`
  (Jan 2015) `301`s / is dead; `0215` onward is live. Lower bound for
  `(year, month)` input validation. (Probed via `curl` 2026-09-05, walking
  the archive until the boundary; `curl`, not WebFetch — both HMRC hosts
  return spurious `404`s to WebFetch’s user agent.)
- **Schema is identical across both sources.** Same root
  `<exchangeRateMonthList Period="DD/Mon/YYYY to DD/Mon/YYYY">`, same five
  `<exchangeRate>` child elements. Only cosmetic diff: legacy’s XML
  declaration omits `encoding="UTF-8"`; `xml.etree.ElementTree` handles
  both. One parser covers both sources.
- **Rates agree across sources in the overlap, but string form differs.**
  For 2023-03, legacy `1.605` vs API `1.6050` — trailing zeros only,
  numerically equal. The collision-fold equality check (and any
  cross-source comparison) must compare **`Decimal`, never the raw
  string** — `Decimal("1.605") == Decimal("1.6050")` is `True`.
- **Currency coverage varies by era.** Sep 2017 legacy has 167
  `<exchangeRate>` rows; some currencies present in current data are simply
  absent in older months. `UnknownCurrencyError` on an old lookup is a
  legitimate outcome, not a bug.
- XML schema (verified by live fetch of `monthly_xml_2026-6.xml`, 2026-06-15):

  ```xml
  <exchangeRateMonthList Period="01/Jun/2026 to 30/Jun/2026">
    <exchangeRate>
      <countryName>...</countryName>
      <countryCode>...</countryCode>
      <currencyName>...</currencyName>
      <currencyCode>...</currencyCode>
      <rateNew>...</rateNew>
    </exchangeRate>
    <!-- repeated per currency -->
  </exchangeRateMonthList>
  ```

  `Period` attr format is `DD/Mon/YYYY to DD/Mon/YYYY`. `%b` (locale month
  abbreviation) is locale-dependent — use an explicit month-name map rather
  than relying on `strptime("%d/%b/%Y")` with the default C locale.
- `countryCode` is **not ISO** (first entry is Abu Dhabi → `DH`; ISO for the
  UAE is `AE`). Treat it as opaque metadata, never as a queryable key.
- A `currencyCode` repeats across entries: the West/Central African CFA
  francs and the East Caribbean dollar each get one `<exchangeRate>` row per
  member country — `XOF` ×8 (Benin, Burkina Faso, …), `XCD` ×7 (Antigua,
  Dominica, …), `XAF` ×6 — all carrying the same rate. So the raw XML has
  multiple `<exchangeRate>` per currency. See collision policy under
  `MonthlyRates` below. (EUR is **not** one of these — HMRC emits a single
  row with `countryName` = `Eurozone`. Verified in both a 2017-09 and a
  2026-06 file.)
- **XML is the format. We don’t add CSV unless XML stops being an option** —
  e.g. HMRC drops the XML endpoint. It’s not a v1-deferral; it’s a standing
  decision. `xml.etree.ElementTree` (stdlib) handles XML cleanly, the schema
  is fetch-verified, and a second format is parsing surface and test surface
  for no benefit while XML works. If CSV ever becomes the only option, fetch
  a real file and confirm header/column order before parsing — don’t build
  against a guessed schema.
- A month with no published data (too far in the future, or before a
  source’s archive starts) is a `404` from the trade-tariff API or a `301`
  from the legacy host (see table) — surface either as
  `RateDataNotAvailableError`, not a generic network error.

## Dependency policy

**Runtime: `httpx` only.** Rationale, since “fewest deps” and “async-ready”
pull in different directions:

- `requests` has no async client; `aiohttp` has no sync client. Using both
  to cover sync+async = two deps with inconsistent APIs.
- `httpx` gives one dependency and one API shape (`httpx.Client` /
  `httpx.AsyncClient`) for both. This is the better trade-off than
  requests + `asyncio.to_thread` shims, which would be “zero deps” but not
  *actual* non-blocking I/O.
- Parsing: stdlib only — `xml.etree.ElementTree`, `decimal.Decimal`,
  `datetime`. (Stdlib `csv` only enters the picture in the XML-dropped
  contingency — see Data source.)

If you (future Claude Code session) disagree with the httpx call after
seeing the real implementation effort, that’s a fine thing to revisit — just
update this section with the new rationale, don’t silently drift.

**Dev-only** (not shipped): `pytest`, `pytest-asyncio`, `mypy`, `respx` (mocks
`httpx` for tests, avoids live HTTP in the test suite). “Fewest deps” applies
to the runtime dependency tree, not test tooling.

## Public API shape

```python
from hmrc_fx_rates import HMRCFxRatesClient

client = HMRCFxRatesClient()  # cache_dir resolved per "Caching" below

rates = client.get_monthly_rates(2026, 6)        # sync, by year/month
rates = client.get_monthly_rates(date(2026, 6, 15))  # date/datetime → month extracted, day ignored

async with HMRCFxRatesClient() as client:
    rates = await client.aget_monthly_rates(2026, 6)
```

- One client class with both sync (`get_monthly_rates`) and async
  (`aget_monthly_rates`) methods, sharing cache/parsing logic — don’t fork
  into two parallel implementations.
- Accept `int, int`, `date`, or `datetime` for the month argument (extra
  overload, not separate functions). Use **plain `isinstance` checks**, not
  `singledispatchmethod`: singledispatch keys on the first arg’s type only,
  so it can’t distinguish two-`int` from one-`date` without awkward
  registration. isinstance is both less code and clearer here.
- Module-level `hmrc_fx_rates.get_monthly_rates(...)` /
  `aget_monthly_rates(...)` are provided for one-off lookups — each runs a
  throwaway `HMRCFxRatesClient` in a `with` block and takes `cache_dir` /
  `timeout` kwargs. They share **neither** a connection pool nor the
  in-process coalescing across calls, so repeated use should make one
  client and reuse it.
- The client owns lazily-created `httpx.Client` / `httpx.AsyncClient`
  instances. Use `with` / `async with`, or call `close()` / `aclose()`.
  There is deliberately **no `__del__`** cleanup: `__del__` can't `await`
  (so it couldn't close the async client anyway) and runs in a fragile
  interpreter-shutdown context. An unclosed client only leaks a connection
  pool and emits httpx's own `ResourceWarning` — same as raw httpx.

`MonthlyRates` (the return type):

- `period_start: date`, `period_end: date` — from the `Period` attribute.
  Also a sanity check against the requested `(year, month)`: on mismatch
  (HMRC served a different month than the URL implied), **raise** — that’s a
  real bug signal, not something to swallow silently.
- `rates: Mapping[str, Decimal]` keyed by currency code (`currencyCode`).
  Implemented as a read-only `MappingProxyType` so callers can’t mutate
  shared rate data; `rate_for()` is the checked accessor.
- **Collision policy** (currencies repeat across countries — see Data source):
  fold the multiple `<exchangeRate>` rows per currency by **asserting the
  rates are equal** (compared as `Decimal`, not string), and raise an
  `HMRCFxRatesError` subclass if HMRC ever disagrees with itself. Don’t
  silently last/first-wins — a divergence feeds tax math wrong, so fail
  loud. A fixture test on `XOF` (8 countries, one rate) covers the clean
  fold; a hand-built XML with two divergent rows for one currency covers
  the raise.
- `rate_for(currency_code: str) -> Decimal` — raises `UnknownCurrencyError`
  if absent. (Named `rate_for`, **not** `get`: `rates` is a dict, so a `get`
  method would shadow `dict.get`’s return-`None`-on-miss semantics with the
  opposite raising behaviour — a footgun.)
- **Always `Decimal`, never `float`** — this feeds tax calculations.
- Country name/code (`countryName`/`countryCode`) — keep if cheap as opaque
  metadata, but `rates` keyed by currency code is the primary interface
  (`countryCode` is not even ISO; see Data source).

## Caching

- Cache unit = one month’s **raw response body** (XML bytes), keyed as
  `{year}-{month}.xml`. Cache raw bytes, not the parsed `MonthlyRates` —
  keeps the cache format independent of model changes.
- Cache directory resolution order:
1. Explicit `cache_dir` argument to `HMRCFxRatesClient`
1. `HMRC_FX_CACHE_DIR` env var
1. `$XDG_CACHE_HOME/hmrc_fx_rates` if set, else `~/.cache/hmrc_fx_rates`
  - Linux/macOS paths only — personal sandbox tool, no Windows handling
    needed unless that changes.
- **Cache any HTTP 200 indefinitely; never cache a “not available”.** HMRC
  rates don’t change retroactively once published (see Data source), so
  *every* successful response is immutable — there’s no past-vs-current
  distinction to make and no TTL/revalidation needed. The only uncacheable
  response is “not available” (`404` from the API, `301` from legacy — month
  not yet published / out of archive range): surface it as
  `RateDataNotAvailableError` and retry on the next call, don’t persist it.
  This keeps the cache layer free of any `today`/clock dependency, which also
  makes it trivial to test.
- `cache_dir=None` (or `HMRC_FX_CACHE_DIR=""`) disables caching entirely —
  always hits the network. Useful for tests/debugging.
- Cache backend = small `Protocol`: `get(key: str) -> bytes | None`,
  `set(key: str, value: bytes) -> None`. Default = filesystem impl. Lets
  tests swap in a dict-backed fake without touching disk.
- Cache file I/O stays synchronous even on the async path — files are ~35KB,
  not worth an `aiofiles` dependency for this.

### Concurrency — in-process request coalescing (single-flight)

- **Scope: in-process, per `HMRCFxRatesClient` instance.** Concurrent
  lookups for the same month through one client make **one** HTTP call; the
  rest wait and then read the freshly written byte cache. Two separate OS
  processes each fetch once — no file locking, no cross-process guarantee
  (deliberately out of scope).
- **Key = `(year, month)`** (which maps deterministically to one source +
  URL). Coalescing is **per key** — lookups for *different* months never
  block each other.
- Lookup flow: check byte cache → hit, return. Miss → become the leader for
  this key (do the single HTTP call, write the cache) or, if a leader
  already exists, await it and then **re-read the cache** rather than
  fetching.
- **Sync and async need separate primitives** — you can’t share one lock
  across `threading` and `asyncio`. Sync path: a per-key `threading.Lock`
  registry. Async path: a per-key in-flight `asyncio.Task`/`Future` map.
  This is a thin wrapper on each path; the cache / parsing / routing core
  stays single (don’t fork the client).
- **A “not available” result coalesces too** (concurrent callers for an
  unpublished month → one request, all raise `RateDataNotAvailableError`),
  but since it isn’t persisted, the in-flight entry is dropped on
  resolution *regardless of outcome* — the next call retries the network.
- Also drop the in-flight entry on any exception (timeout, connection
  error) so a transient failure doesn’t poison later calls for that month.

## Exceptions

- `HMRCFxRatesError` — base for this package’s own errors.
- `RateDataNotAvailableError(year, month)` — no data for this month: `404`
  from the API, `301` from the legacy host, or a request below
  `EARLIEST_AVAILABLE_MONTH` (raised without a network call). A bad month
  *number* (not 1–12) is a plain `ValueError` from `resolve_source`, not
  this.
- `UnknownCurrencyError(code)` — currency code not present in a given
  month’s data. Also subclasses `KeyError`.
- `RateDataIntegrityError` — HMRC data is internally inconsistent: the
  `Period` doesn’t match the requested `(year, month)`, the same currency
  carries differing rates across its country rows, or the document is
  malformed / a row is missing a field / a rate is non-numeric or ≤ 0.
  Covers the raise-loud cases under `MonthlyRates`.
- Let `httpx`’s own exceptions (timeouts, connection errors) propagate
  rather than wrapping everything — only wrap where the package adds
  meaning (the package-specific errors listed above).

## Project layout

`src/` layout. Package name `hmrc_fx_rates` stays (git dependency, not PyPI —
see Open decisions).

```
.
├── pyproject.toml
├── README.md
├── CLAUDE.md
├── .github/workflows/
│   ├── ci.yml               # ruff + mypy + pytest, push/PR, Python 3.12 & 3.13
│   └── live.yml             # pytest -m live, weekly cron + manual dispatch
├── src/
│   └── hmrc_fx_rates/
│       ├── __init__.py      # public re-exports (incl. module-level get_/aget_monthly_rates)
│       ├── client.py        # HMRCFxRatesClient (sync + async) + module-level helpers
│       ├── models.py        # MonthlyRates, RateEntry
│       ├── parsing.py       # XML parsing (one parser, both sources)
│       ├── sources.py       # URL routing by (year, month) + EARLIEST_AVAILABLE_MONTH
│       ├── coalesce.py      # in-process single-flight (sync + async)
│       ├── cache.py         # CacheBackend protocol + filesystem/null impls
│       └── exceptions.py
└── tests/
    ├── fixtures/             # real committed XML: legacy 0917 + API 2026-6
    ├── test_live.py          # @pytest.mark.live, deselected by default
    └── test_*.py
```

## Testing

- `respx` to mock `httpx` calls — no live HTTP in the unit test suite.
- Commit at least one real fixture XML file (manually downloaded) to
  `tests/fixtures/` for parser tests — don’t hand-write fake XML that might
  not match the real schema’s quirks.
- Cache tests: `tmp_path` for the filesystem backend, dict-backed fake for
  protocol-level tests.
- Mirror sync/async test cases against the same fixtures (`pytest-asyncio`).

## Open decisions / confirm while implementing

- [x] CSV — XML-only by standing decision; revisit only if HMRC drops XML
  (see Data source).
- [x] Earliest month with published monthly XML — **`(2015, 2)`**. Legacy
  archive floor (Jan 2015 is dead); trade-tariff API only goes back to
  2021-01. See `EARLIEST_AVAILABLE_MONTH` under Data source. Probed 2026-09-05.
- [x] Python minimum version — **3.12**, matching the devcontainer base
  image (`mcr.microsoft.com/devcontainers/python:3.12`). Set in
  `pyproject.toml` as `requires-python = ">=3.12"`.
- [x] Packaging/distribution: **git dependency** from the CGT calculator
  repo (a PEP 508 git URL / `[tool.uv.sources]` entry). Not published to
  PyPI, so the package name needn't be globally unique — `hmrc_fx_rates`
  stays.
- CI: GitHub Actions. `ci.yml` runs ruff + pytest on push/PR (Python 3.12
  and 3.13). `live.yml` runs the `@pytest.mark.live` tests against real
  HMRC weekly (cron) + on manual dispatch — those are deselected from the
  normal suite via `addopts = -m "not live"`.
