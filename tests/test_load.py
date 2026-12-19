from ree_pipeline.load import connect, latest_date, load_files


def test_load_is_idempotent(tmp_path, fixtures_dir):
    con = connect(tmp_path / "w.duckdb")
    files = list(fixtures_dir.glob("*/*.json"))
    first = load_files(con, files)
    load_files(con, files)  # second load must replace, not duplicate
    count = con.execute("select count(*) from raw.ree_observations").fetchall()[0][0]
    assert count == first
    logged = con.execute("select count(*) from meta.load_log").fetchall()[0][0]
    assert logged == 2 * len(files)


def test_latest_date(tmp_path, fixtures_dir):
    con = connect(tmp_path / "w.duckdb")
    assert latest_date(con, "demand") is None
    load_files(con, fixtures_dir.glob("demand/*.json"))
    assert str(latest_date(con, "demand")) >= "2024-04-06"
