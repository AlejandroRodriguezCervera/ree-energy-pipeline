from datetime import datetime

from ree_pipeline.parse import parse_document


def test_parse_flat_document(prices_payload):
    rows = parse_document("market_prices", prices_payload)
    titles = {r.series_title for r in rows}
    assert titles == {"PVPC", "Precio mercado spot"}
    # 14 days, one of them 23h long (DST) → 335 hours per series
    assert len(rows) == 2 * 335


def test_timestamps_are_converted_to_utc():
    payload = {
        "included": [
            {
                "id": "1",
                "type": "x",
                "attributes": {
                    "title": "x",
                    "values": [
                        {"value": 1, "datetime": "2024-07-01T00:00:00.000+02:00"},
                        {"value": 2, "datetime": "2024-01-01T00:00:00.000+01:00"},
                    ],
                },
            }
        ]
    }
    rows = parse_document("d", payload)
    assert rows[0].ts_utc == datetime(2024, 6, 30, 22, 0)
    assert rows[1].ts_utc == datetime(2023, 12, 31, 23, 0)
    assert rows[0].ts_local.endswith("+02:00")


def test_nested_content_is_flattened_with_group():
    payload = {
        "included": [
            {
                "type": "Renovable",
                "id": "g",
                "attributes": {
                    "title": "Renovable",
                    "content": [
                        {
                            "type": "Eólica",
                            "id": "e",
                            "attributes": {
                                "title": "Eólica",
                                "type": "Renovable",
                                "values": [{"value": "5", "datetime": "2024-01-01T00:00:00+01:00"}],
                            },
                        }
                    ],
                },
            }
        ]
    }
    [row] = parse_document("balance", payload)
    assert row.series_title == "Eólica"
    assert row.series_group == "Renovable"
    assert row.value == 5.0


def test_null_values_are_kept_as_none():
    payload = {
        "included": [
            {
                "id": "1",
                "attributes": {
                    "title": "t",
                    "values": [{"value": None, "datetime": "2024-01-01T00:00:00+01:00"}],
                },
            }
        ]
    }
    [row] = parse_document("d", payload)
    assert row.value is None


def test_real_response_quarter_hour_prices():
    """Recorded REE response (Nov 2025): spot clears in 15-min periods, PVPC stays hourly."""
    import json
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "real_sample" / "prices_2025-11-01_02.json"
    rows = parse_document("market_prices", json.loads(path.read_text()))
    by_series = {}
    for r in rows:
        by_series.setdefault(r.series_title, []).append(r)
    assert len(by_series["PVPC"]) == 48
    assert len(by_series["Precio mercado spot"]) == 192
    assert all(r.ts_utc.minute in (0, 15, 30, 45) for r in rows)


def test_real_generation_response_has_total():
    import json
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "real_sample" / "generation_2025-11-01_02.json"
    rows = parse_document("generation_mix", json.loads(path.read_text()))
    totals = [r for r in rows if r.series_title == "Generación total"]
    parts = [r for r in rows if r.series_title != "Generación total"]
    day1 = [r.value for r in parts if r.ts_local.startswith("2025-11-01")]
    assert abs(sum(day1) - totals[0].value) / totals[0].value < 0.01
