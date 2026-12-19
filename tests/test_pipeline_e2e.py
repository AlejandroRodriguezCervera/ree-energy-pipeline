"""End-to-end: fixtures → DuckDB → dbt build (models + data tests) → HTML report."""

import os

import duckdb
import pytest

from ree_pipeline.load import connect, load_files


@pytest.mark.slow
def test_full_pipeline_offline(tmp_path, fixtures_dir, monkeypatch):
    warehouse = tmp_path / "w.duckdb"
    monkeypatch.setenv("REE_WAREHOUSE_PATH", str(warehouse))
    con = connect(warehouse)
    load_files(con, fixtures_dir.glob("*/*.json"))
    con.close()

    from dbt.cli.main import dbtRunner

    from ree_pipeline.config import DBT_PROJECT_DIR

    res = dbtRunner().invoke(
        [
            "build",
            "--project-dir",
            str(DBT_PROJECT_DIR),
            "--profiles-dir",
            str(DBT_PROJECT_DIR),
            "--target-path",
            str(tmp_path / "target"),
            "--log-path",
            str(tmp_path / "logs"),
        ]
    )
    assert res.success

    con = duckdb.connect(str(warehouse))
    dst_hours = con.execute(
        "select priced_hours from marts.fct_market_daily where date_day = '2024-03-31'"
    ).fetchall()[0][0]
    assert dst_hours == 23  # spring-forward day has 23 local hours
    con.close()

    from ree_pipeline.report import build_report

    out = build_report(warehouse, tmp_path / "site")
    assert "Renewables supplied" in out.read_text()
    assert os.path.exists(tmp_path / "site" / "market_monthly.csv")
