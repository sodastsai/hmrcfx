# Test fixtures

Real, unmodified HMRC responses. Do not hand-edit — re-download if a schema
detail needs re-verifying.

| File | Source | Fetched | Command |
|---|---|---|---|
| `exrates-monthly-0917.xml` | Legacy archive (`www.hmrc.gov.uk`) | 2026-09-05 | `curl -sS https://www.hmrc.gov.uk/softwaredevelopers/rates/exrates-monthly-0917.xml` |
| `monthly_xml_2026-6.xml` | Trade-tariff API | 2026-09-05 | `curl -sS https://www.trade-tariff.service.gov.uk/api/v2/exchange_rates/files/monthly_xml_2026-6.xml` |

`0917` (Sep 2017) is the legacy-only range; `2026-6` is the API range and the
month whose schema is documented in `CLAUDE.md`.
