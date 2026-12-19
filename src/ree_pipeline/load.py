"""Load step: parse landed JSON and upsert it into the DuckDB `raw` schema."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from .parse import parse_document

log = logging.getLogger(__name__)

DDL = """
create schema if not exists raw;
create schema if not exists meta;

create table if not exists raw.ree_observations (
    dataset       varchar   not null,
    series_id     varchar   not null,
    series_title  varchar   not null,
    series_type   varchar,
    series_group  varchar,
    ts_utc        timestamp not null,
    ts_local      varchar   not null,
    value         double,
    percentage    double,
    source_file   varchar   not null,
    loaded_at     timestamp not null default current_timestamp,
    primary key (dataset, series_id, ts_utc)
);

create table if not exists meta.load_log (
    source_file  varchar   not null,
    dataset      varchar   not null,
    rows_loaded  integer   not null,
    extracted_at timestamp,
    loaded_at    timestamp not null default current_timestamp
);
"""


def connect(path: Path) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(DDL)
    return con


def load_file(con: duckdb.DuckDBPyConnection, path: Path) -> int:
    envelope = json.loads(path.read_text())
    meta = envelope["_meta"]
    rows = parse_document(meta["dataset"], envelope["payload"])
    if not rows:
        log.warning("%s contained no observations", path.name)
        return 0
    df = pd.DataFrame([asdict(r) for r in rows])
    df["source_file"] = path.name
    # Idempotent upsert: re-loading a file (or a revised window) replaces old values.
    con.register("incoming", df)
    con.execute(
        """
        insert or replace into raw.ree_observations
            (dataset, series_id, series_title, series_type, series_group,
             ts_utc, ts_local, value, percentage, source_file)
        select dataset, series_id, series_title, series_type, series_group,
               ts_utc, ts_local, value, percentage, source_file
        from incoming
        """
    )
    con.unregister("incoming")
    con.execute(
        "insert into meta.load_log (source_file, dataset, rows_loaded, extracted_at) "
        "values (?, ?, ?, ?)",
        [path.name, meta["dataset"], len(df), meta.get("extracted_at")],
    )
    return len(df)


def load_files(con: duckdb.DuckDBPyConnection, paths: Iterable[Path]) -> int:
    total = 0
    for path in sorted(paths):
        total += load_file(con, path)
    return total


def latest_date(con: duckdb.DuckDBPyConnection, dataset: str) -> date | None:
    rows = con.execute(
        "select max(ts_utc)::date from raw.ree_observations where dataset = ?", [dataset]
    ).fetchall()
    return rows[0][0] if rows else None
