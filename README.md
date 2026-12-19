# Spanish Electricity Market Pipeline

[![CI](https://github.com/AlejandroRodriguezCervera/ree-energy-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/AlejandroRodriguezCervera/ree-energy-pipeline/actions/workflows/ci.yml)
[![Daily pipeline](https://github.com/AlejandroRodriguezCervera/ree-energy-pipeline/actions/workflows/pipeline.yml/badge.svg)](https://github.com/AlejandroRodriguezCervera/ree-energy-pipeline/actions/workflows/pipeline.yml)

A production-style ELT pipeline that collects Spain's electricity market data from the
**Red Eléctrica (REE) open-data API**, models it with **dbt on DuckDB**, tests it, and publishes
a **daily-refreshed dashboard** with GitHub Actions and GitHub Pages.

**Live dashboard:** https://alejandrorodriguezcervera.github.io/ree-energy-pipeline/

It answers questions like:

- How much of Spain's power now comes from renewables, and how fast is that changing?
- How deep is the solar "duck curve", and when during the day does power become almost free?
- How strongly do renewables push the wholesale price down?
- How many hours a month does the market clear at zero or negative prices?

## What the data shows (snapshot: Jan 2022 to Dec 2026)

| Year | Avg spot price (€/MWh) | Renewable share | Solar share | Hours at ≤ 0 €/MWh | Carbon intensity (gCO₂/kWh) |
|------|-----------------------:|----------------:|------------:|-------------------:|----------------------------:|
| 2022 | 167.7 | 42.8% | 11.7% |   3 | 163 |
| 2023 |  87.4 | 51.2% | 16.0% | 109 | 123 |
| 2024 |  62.9 | 56.8% | 18.6% | 784 | 103 |
| 2025 |  65.5 | 55.6% | 19.9% | 797 | 103 |
| 2026 | 100.7 | 55.5% | 23.0% | 954 | 106 |

- **Zero-price hours went from 3 in 2022 to 954 in 2026.** Solar capacity has grown faster than
  daytime demand and storage, so the market regularly clears at or below zero around midday.
- **The duck curve is deep.** In Q2 2026 the average spot price was about 4 €/MWh between
  13:00 and 15:00 and about 114 €/MWh at 21:00, when solar drops off and gas sets the price. That
  evening spread is the economic case for batteries.
- **Over the last 12 months, days with more renewables had much cheaper power** (Pearson r ≈ -0.8
  between daily renewable share and the daily average spot price). This is a correlation that
  reflects the merit-order effect; it is not a causal estimate, because season, gas prices and
  demand move together with renewable output.
- **Carbon intensity fell by about a third** between 2022 and 2024, then flattened, while gas
  combined-cycle plants still cover the evening peak.

Annual figures are simple means of monthly values; shares are weighted by generation. The
dashboard recomputes everything each morning.

## Architecture

```mermaid
flowchart LR
    API[REE REData API<br/>apidatos.ree.es] -->|httpx, retries,<br/>rate limiting, chunking| RAW[(Landed JSON<br/>data/raw/)]
    RAW -->|parse + idempotent upsert| DUCK[(DuckDB<br/>raw schema)]
    DUCK --> STG[dbt staging<br/>views]
    STG --> INT[dbt intermediate]
    INT --> MARTS[dbt marts<br/>facts and dims]
    SEED[seed: technology<br/>mapping ES→EN] --> INT
    MARTS --> REPORT[Plotly dashboard<br/>static HTML]
    REPORT --> PAGES[GitHub Pages]
    subgraph Orchestration
      GHA[GitHub Actions<br/>daily cron]
      DAG[Dagster asset graph<br/>local]
    end
```

| Layer | What it does | Key choices |
|-------|--------------|-------------|
| **Extract** (`src/ree_pipeline/client.py`, `extract.py`) | Calls 4 REE widgets, splits long ranges into windows the API accepts, retries 429/5xx with exponential back-off, throttles requests | Raw responses are landed **unchanged** as JSON with metadata, written atomically. The warehouse can always be rebuilt from disk without calling the API again |
| **Load** (`parse.py`, `load.py`) | Flattens the JSON:API documents (including nested series) into one long table, `raw.ree_observations` | `INSERT OR REPLACE` on `(dataset, series_id, ts_utc)` makes loads **idempotent**, so REE's revisions of recent data simply overwrite old values. Every load is logged in `meta.load_log` |
| **Transform** (`transform/`) | dbt staging → intermediate → marts | Timezone handling in one macro; 15-minute prices (since Oct 2025) normalised to hourly; technologies mapped through a seed, with a fallback so new REE series are never dropped |
| **Test** | 47 dbt data tests + 16 pytest tests | Range checks, uniqueness, gap detection, **reconciliation against REE's own total**, DST checks, source freshness |
| **Serve** (`report.py`) | Static HTML dashboard with Plotly | No server to maintain; deployed to GitHub Pages every morning |
| **Orchestrate** | GitHub Actions cron in production; Dagster asset graph locally | The CLI, Dagster and CI all run the same code path |

### Data sources

| Dataset | REE endpoint | Grain | Since |
|---------|--------------|-------|-------|
| `market_prices` | `mercados/precios-mercados-tiempo-real` | hourly; 15-minute spot since Oct 2025 | 2022 |
| `generation_mix` | `generacion/estructura-generacion` | daily × technology | 2022 |
| `demand` | `demanda/evolucion` | daily | 2022 |
| `co2_emissions` | `generacion/no-renovables-detalle-emisiones-CO2` | daily × technology | 2022 |

### dbt models

```
sources: raw.ree_observations
staging:      stg_ree__market_prices, stg_ree__generation, stg_ree__demand, stg_ree__co2_emissions
intermediate: int_prices_hourly, int_generation_by_technology
marts:        dim_date, fct_prices_hourly, fct_generation_daily, fct_market_daily, mart_market_monthly
```

Run `make docs` to browse the full lineage graph and column documentation.

## Engineering problems this project handles

- **Daylight saving time.** Prices are grouped by UTC hour and labelled in Madrid time, so the
  23-hour spring day and the 25-hour autumn day are both correct. A dbt test checks that every
  complete day has 23 to 25 priced hours, and a pytest test checks the 2024-03-31 case.
- **A market-design change mid-series.** On 1 October 2025 the Iberian day-ahead market moved
  to 15-minute products. Staging keeps the native grain; `int_prices_hourly` averages to hours so
  the history stays comparable. A recorded real API response covers this in the tests.
- **API limits.** Each dataset declares how many days fit in one request (28 for hourly data,
  365 for daily data), and the client splits ranges accordingly.
- **Late revisions.** Incremental runs re-download a 7-day look-back window and upsert it.
- **Schema drift.** REE renamed and added technologies over time (for example *Motor combustión
  interna* and *Biocombustibles*). Unmapped names fall back to REE's own renewable flag, and a
  warning-level test flags them for the seed.
- **Silent data loss.** `assert_generation_matches_ree_total` checks that the sum of our
  per-technology rows matches REE's own published total within 1% on every day.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/AlejandroRodriguezCervera/ree-energy-pipeline.git
cd ree-energy-pipeline
make install

# Offline demo on the bundled synthetic fixtures (no API calls, a few seconds)
make demo            # → site-demo/index.html

# Real data
make backfill        # history since 2022-01-01 (about 80 API calls, a few minutes)
make run             # incremental extract/load → dbt build → dashboard in site/
```

Other commands:

```bash
uv run ree-pipeline --help          # backfill | incremental | reload | transform | report | run
make dagster                        # Dagster UI with the asset graph and a daily schedule
make docs                           # dbt docs and lineage
make test lint
```

Configuration is through environment variables: `REE_START_DATE`, `REE_LOOKBACK_DAYS`,
`REE_WAREHOUSE_PATH`, `REE_DATA_DIR`.

## CI/CD

- **`ci.yml`** (every push and PR): ruff, pytest (unit tests plus an end-to-end run of the full
  pipeline and all dbt tests on offline fixtures), and Dagster definition validation.
- **`pipeline.yml`** (daily at 06:30 UTC, and on demand): restores cached raw files, downloads
  only new windows, refreshes the look-back window, runs `dbt build` and `dbt source freshness`,
  builds the dashboard, deploys it to GitHub Pages, and uploads the DuckDB file as an artifact.

## Project layout

```
├── src/ree_pipeline/      # extract, load, CLI, report
├── transform/             # dbt project (models, seeds, tests, macros)
├── orchestration/         # Dagster definitions
├── tests/                 # pytest; fixtures/raw = synthetic, fixtures/real_sample = recorded API
├── scripts/               # fixture generator
└── .github/workflows/     # CI and the daily pipeline
```

## Notes

- Data: © Red Eléctrica de España, published through the REData API under REE's
  terms of use. This project is not affiliated with REE.
- The files in `tests/fixtures/raw` are synthetic and only exist so tests run offline. They are
  never used for analysis.
- Spot price is the OMIE day-ahead price for the Spanish zone as published by REE; PVPC is the
  energy term of Spain's regulated retail tariff.

## License

MIT
