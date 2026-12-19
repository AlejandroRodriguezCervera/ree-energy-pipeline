"""Command-line entry point: `ree-pipeline --help`."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import typer

from . import config
from .client import REEClient
from .extract import extract
from .load import connect, latest_date, load_files

app = typer.Typer(add_completion=False, help=__doc__, no_args_is_help=True)
MADRID = ZoneInfo("Europe/Madrid")

DatasetOpt = Annotated[
    list[str] | None,
    typer.Option("--dataset", "-d", help="Dataset(s) to process. Default: all."),
]


def _today() -> date:
    return datetime.now(MADRID).date()


def _datasets(names: list[str] | None) -> list[config.Dataset]:
    if not names:
        return list(config.DATASETS.values())
    unknown = set(names) - set(config.DATASETS)
    if unknown:
        raise typer.BadParameter(f"unknown dataset(s): {', '.join(sorted(unknown))}")
    return [config.DATASETS[n] for n in names]


@app.callback()
def _main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )


@app.command()
def backfill(
    start: Annotated[str, typer.Option(help="YYYY-MM-DD")] = config.DEFAULT_START_DATE,
    end: Annotated[str | None, typer.Option(help="YYYY-MM-DD, default today")] = None,
    dataset: DatasetOpt = None,
) -> None:
    """Download a historical range (skips windows already on disk) and load it."""
    start_d = date.fromisoformat(start)
    end_d = date.fromisoformat(end) if end else _today()
    con = connect(config.WAREHOUSE_PATH)
    with REEClient() as client:
        for ds in _datasets(dataset):
            landed = extract(ds, start_d, end_d, client)
            rows = load_files(con, (f.path for f in landed))
            typer.echo(f"{ds.name}: {len(landed)} windows, {rows:,} rows upserted")


@app.command()
def incremental(dataset: DatasetOpt = None) -> None:
    """Fetch from the latest loaded date minus a look-back window up to today."""
    con = connect(config.WAREHOUSE_PATH)
    today = _today()
    with REEClient() as client:
        for ds in _datasets(dataset):
            last = latest_date(con, ds.name)
            start_d = (
                last - timedelta(days=config.INCREMENTAL_LOOKBACK_DAYS)
                if last
                else date.fromisoformat(config.DEFAULT_START_DATE)
            )
            landed = extract(ds, start_d, today, client, overwrite=True)
            rows = load_files(con, (f.path for f in landed))
            typer.echo(f"{ds.name}: {start_d} → {today}, {rows:,} rows upserted")


@app.command()
def reload(raw_dir: Annotated[Path, typer.Option()] = config.RAW_DIR) -> None:
    """Rebuild the raw tables from landed JSON only (no API calls)."""
    con = connect(config.WAREHOUSE_PATH)
    rows = load_files(con, raw_dir.glob("*/*.json"))
    typer.echo(f"{rows:,} rows upserted from {raw_dir}")


@app.command()
def transform(
    select: Annotated[str | None, typer.Option(help="dbt selector")] = None,
) -> None:
    """Run `dbt build` (models + tests) against the warehouse."""
    from .transform import dbt

    args = ["build"] + (["--select", select] if select else [])
    dbt(*args)


@app.command()
def report(
    out_dir: Annotated[Path, typer.Option()] = config.SITE_DIR,
    inline_js: Annotated[bool, typer.Option(help="Embed plotly.js (offline file)")] = False,
) -> None:
    """Render the static HTML dashboard from the marts."""
    from .report import build_report

    path = build_report(config.WAREHOUSE_PATH, out_dir, inline_js=inline_js)
    typer.echo(f"report written to {path}")


@app.command()
def run(dataset: DatasetOpt = None) -> None:
    """Incremental extract + load, dbt build, and report: the daily job."""
    incremental(dataset)
    transform()
    report()


if __name__ == "__main__":
    app()
