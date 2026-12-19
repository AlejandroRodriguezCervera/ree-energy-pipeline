"""Dagster code location: the same pipeline as the CLI, as a lineage-aware asset graph.

    dagster dev -m orchestration.definitions

Asset graph:  ree/ree_observations (extract+load) → dbt staging → marts → dashboard
"""

from datetime import date, timedelta

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from ree_pipeline import config
from ree_pipeline.client import REEClient
from ree_pipeline.extract import extract
from ree_pipeline.load import connect, latest_date, load_files

dbt_project = DbtProject(project_dir=config.DBT_PROJECT_DIR, profiles_dir=config.DBT_PROJECT_DIR)
dbt_project.prepare_if_dev()


@dg.asset(
    key=["ree", "ree_observations"],
    group_name="ingestion",
    kinds={"python", "duckdb"},
    description="Incremental extract from the REE API, landed as JSON and upserted to raw.",
)
def ree_observations(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    con = connect(config.WAREHOUSE_PATH)
    today = date.today()
    upserted: dict[str, int] = {}
    with REEClient() as client:
        for ds in config.DATASETS.values():
            last = latest_date(con, ds.name)
            start = (
                last - timedelta(days=config.INCREMENTAL_LOOKBACK_DAYS)
                if last
                else date.fromisoformat(config.DEFAULT_START_DATE)
            )
            landed = extract(ds, start, today, client, overwrite=True)
            upserted[ds.name] = load_files(con, (f.path for f in landed))
            context.log.info("%s: %s rows from %s", ds.name, upserted[ds.name], start)
    total = con.execute("select count(*) from raw.ree_observations").fetchall()[0][0]
    con.close()
    return dg.MaterializeResult(
        metadata={"rows_upserted": dg.MetadataValue.json(upserted), "total_rows": total}
    )


@dbt_assets(manifest=dbt_project.manifest_path)
def ree_dbt_models(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


@dg.asset(
    deps=[
        dg.AssetKey(["marts", "mart_market_monthly"]),
        dg.AssetKey(["marts", "fct_market_daily"]),
    ],
    group_name="reporting",
    kinds={"plotly", "html"},
    description="Static dashboard published to GitHub Pages.",
)
def dashboard() -> dg.MaterializeResult:
    from ree_pipeline.report import build_report

    path = build_report(config.WAREHOUSE_PATH, config.SITE_DIR)
    return dg.MaterializeResult(metadata={"path": str(path)})


daily_job = dg.define_asset_job("daily_refresh", selection=dg.AssetSelection.all())

defs = dg.Definitions(
    assets=[ree_observations, ree_dbt_models, dashboard],
    jobs=[daily_job],
    schedules=[
        dg.ScheduleDefinition(
            job=daily_job, cron_schedule="30 7 * * *", execution_timezone="Europe/Madrid"
        )
    ],
    resources={"dbt": DbtCliResource(project_dir=dbt_project)},
)
