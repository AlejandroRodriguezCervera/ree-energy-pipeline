.PHONY: install fixtures demo backfill run test lint dagster docs clean

install:            ## Install with dev + orchestration extras
	uv sync --all-extras

fixtures:           ## Regenerate the synthetic offline fixtures
	uv run python scripts/make_fixtures.py

demo:               ## Run the whole pipeline offline on fixtures (no API calls)
	REE_WAREHOUSE_PATH=data/demo.duckdb uv run ree-pipeline reload --raw-dir tests/fixtures/raw
	REE_WAREHOUSE_PATH=$(CURDIR)/data/demo.duckdb uv run ree-pipeline transform
	REE_WAREHOUSE_PATH=data/demo.duckdb uv run ree-pipeline report --out-dir site-demo

backfill:           ## Download history from REE_START_DATE (default 2022-01-01)
	uv run ree-pipeline backfill

run:                ## Daily job: incremental extract/load → dbt build → dashboard
	uv run ree-pipeline run

test:
	uv run pytest -q

lint:
	uv run ruff check . && uv run ruff format --check .

dagster:            ## Open the Dagster UI with the asset graph
	uv run dagster dev -m orchestration.definitions

docs:               ## dbt docs with lineage graph
	cd transform && REE_WAREHOUSE_PATH=$(CURDIR)/data/warehouse.duckdb uv run dbt docs generate --profiles-dir . && uv run dbt docs serve --profiles-dir .

clean:
	rm -rf data site site-demo transform/target transform/logs
