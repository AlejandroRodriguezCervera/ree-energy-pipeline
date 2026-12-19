"""Generate small, SYNTHETIC fixture files in the exact REE response format.

They let unit tests and CI run the whole pipeline offline (no API calls) and include a
DST change (2024-03-31) so timezone handling is exercised. The numbers are plausible
but made up: never use them for analysis.

    python scripts/make_fixtures.py
"""

from __future__ import annotations

import json
import math
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "raw"
START, END = date(2024, 3, 25), date(2024, 4, 7)
rng = random.Random(42)

TECHS = {  # name: (type, typical daily MWh)
    "Hidráulica": ("Renovable", 90_000),
    "Turbinación bombeo": ("No-Renovable", 12_000),
    "Nuclear": ("No-Renovable", 150_000),
    "Ciclo combinado": ("No-Renovable", 70_000),
    "Eólica": ("Renovable", 190_000),
    "Solar fotovoltaica": ("Renovable", 120_000),
    "Solar térmica": ("Renovable", 6_000),
    "Otras renovables": ("Renovable", 11_000),
    "Cogeneración": ("No-Renovable", 40_000),
    "Residuos no renovables": ("No-Renovable", 2_000),
    "Residuos renovables": ("Renovable", 1_500),
}
CO2_FACTOR = {  # tCO2/MWh
    "Ciclo combinado": 0.37,
    "Cogeneración": 0.38,
    "Residuos no renovables": 0.24,
}


def iso(dt: datetime) -> str:
    return dt.astimezone(MADRID).isoformat(timespec="milliseconds")


def days() -> list[date]:
    return [START + timedelta(days=i) for i in range((END - START).days + 1)]


def local_midnight(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=MADRID)


def series(id_: str, title: str, values: list[dict], type_: str | None = None) -> dict:
    attrs = {"title": title, "type": type_, "values": values}
    return {"type": title, "id": id_, "attributes": attrs}


def envelope(name: str, widget: str, trunc: str, included: list[dict]) -> dict:
    return {
        "_meta": {
            "dataset": name,
            "endpoint": widget,
            "time_trunc": trunc,
            "start": START.isoformat(),
            "end": END.isoformat(),
            "extracted_at": "2024-04-08T06:00:00+00:00",
            "synthetic": True,
        },
        "payload": {"data": {"type": name, "id": "synthetic"}, "included": included},
    }


def prices() -> dict:
    spot, pvpc = [], []
    t = local_midnight(START).astimezone(UTC)
    end = local_midnight(END + timedelta(days=1)).astimezone(UTC)
    while t < end:
        h = t.astimezone(MADRID).hour
        solar_dip = 45 * math.exp(-((h - 14) ** 2) / 8)  # the "duck curve"
        p = max(-1.0, 70 - solar_dip + 15 * (h in (20, 21, 22)) + rng.gauss(0, 6))
        spot.append({"value": round(p, 2), "percentage": None, "datetime": iso(t)})
        pvpc.append({"value": round(p * 1.6 + 40, 2), "percentage": None, "datetime": iso(t)})
        t += timedelta(hours=1)
    return envelope(
        "market_prices",
        "/es/datos/mercados/precios-mercados-tiempo-real",
        "hour",
        [series("1001", "PVPC", pvpc), series("600", "Precio mercado spot", spot)],
    )


def generation() -> tuple[dict, dict, dict]:
    by_tech: dict[str, list[dict]] = {k: [] for k in TECHS}
    totals, co2, demand = [], {k: [] for k in CO2_FACTOR}, []
    for d in days():
        vals = {k: base * rng.uniform(0.8, 1.2) for k, (_, base) in TECHS.items()}
        total = sum(vals.values())
        for k, v in vals.items():
            by_tech[k].append(
                {"value": round(v, 1), "percentage": v / total, "datetime": iso(local_midnight(d))}
            )
            if k in CO2_FACTOR:
                co2[k].append(
                    {
                        "value": round(v * CO2_FACTOR[k], 1),
                        "percentage": None,
                        "datetime": iso(local_midnight(d)),
                    }
                )
        totals.append(
            {"value": round(total, 1), "percentage": 1, "datetime": iso(local_midnight(d))}
        )
        demand.append(
            {
                "value": round(total * rng.uniform(0.9, 0.97), 1),
                "percentage": None,
                "datetime": iso(local_midnight(d)),
            }
        )
    gen_series = [series(str(i), k, v, TECHS[k][0]) for i, (k, v) in enumerate(by_tech.items())]
    gen_series.append(series("10025", "Generación total", totals, "Generación total"))
    co2_series = [series(f"c{i}", k, v) for i, (k, v) in enumerate(co2.items())]
    return (
        envelope("generation_mix", "/es/datos/generacion/estructura-generacion", "day", gen_series),
        envelope("demand", "/es/datos/demanda/evolucion", "day", [series("d", "Demanda", demand)]),
        envelope(
            "co2_emissions",
            "/es/datos/generacion/no-renovables-detalle-emisiones-CO2",
            "day",
            co2_series,
        ),
    )


def main() -> None:
    docs = [prices(), *generation()]
    for doc in docs:
        path = OUT / doc["_meta"]["dataset"] / f"{START}_{END}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
        print("wrote", path.relative_to(OUT.parents[2]))


if __name__ == "__main__":
    main()
