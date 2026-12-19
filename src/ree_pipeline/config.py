"""Static configuration: which REE widgets we ingest and how."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

API_BASE_URL = os.getenv("REE_API_BASE_URL", "https://apidatos.ree.es")
API_LANG = "es"  # Spanish titles are the canonical ones; dbt maps them to English.

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("REE_DATA_DIR", PROJECT_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
WAREHOUSE_PATH = Path(os.getenv("REE_WAREHOUSE_PATH", DATA_DIR / "warehouse.duckdb"))
DBT_PROJECT_DIR = PROJECT_ROOT / "transform"
SITE_DIR = Path(os.getenv("REE_SITE_DIR", PROJECT_ROOT / "site"))

DEFAULT_START_DATE = os.getenv("REE_START_DATE", "2022-01-01")
# REE revises recent data (e.g. measured vs. scheduled values), so incremental runs
# re-download a short trailing window and upsert it.
INCREMENTAL_LOOKBACK_DAYS = int(os.getenv("REE_LOOKBACK_DAYS", "7"))


@dataclass(frozen=True)
class Dataset:
    """One REE widget we ingest.

    The REData API answers `GET /{lang}/datos/{category}/{widget}` with a JSON:API-like
    document whose `included` array holds one or more time series. Long ranges at fine
    granularity are rejected, so each dataset declares how many days fit in one request.
    """

    name: str
    category: str
    widget: str
    time_trunc: str
    chunk_days: int
    description: str

    @property
    def path(self) -> str:
        return f"/{API_LANG}/datos/{self.category}/{self.widget}"


DATASETS: dict[str, Dataset] = {
    d.name: d
    for d in [
        Dataset(
            name="market_prices",
            category="mercados",
            widget="precios-mercados-tiempo-real",
            time_trunc="hour",
            chunk_days=28,
            description="Day-ahead spot price and PVPC regulated tariff (EUR/MWh)",
        ),
        Dataset(
            name="generation_mix",
            category="generacion",
            widget="estructura-generacion",
            time_trunc="day",
            chunk_days=365,
            description="Daily generation by technology (MWh)",
        ),
        Dataset(
            name="demand",
            category="demanda",
            widget="evolucion",
            time_trunc="day",
            chunk_days=365,
            description="Daily electricity demand (MWh)",
        ),
        Dataset(
            name="co2_emissions",
            category="generacion",
            widget="no-renovables-detalle-emisiones-CO2",
            time_trunc="day",
            chunk_days=365,
            description="Daily CO2-equivalent emissions by technology (tCO2eq)",
        ),
    ]
}
