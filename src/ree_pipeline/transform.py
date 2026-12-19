"""Run dbt programmatically so the CLI, Dagster and CI share one code path."""

from __future__ import annotations

import os

from .config import DBT_PROJECT_DIR, WAREHOUSE_PATH


def dbt(*args: str) -> None:
    from dbt.cli.main import dbtRunner

    os.environ.setdefault("REE_WAREHOUSE_PATH", str(WAREHOUSE_PATH))
    result = dbtRunner().invoke(
        [*args, "--project-dir", str(DBT_PROJECT_DIR), "--profiles-dir", str(DBT_PROJECT_DIR)]
    )
    if not result.success:
        raise RuntimeError(f"dbt {' '.join(args)} failed: {result.exception or 'see logs'}")
