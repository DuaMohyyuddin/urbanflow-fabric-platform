"""Schema-drift guard for the Bronze read.

The TLC adds `cbd_congestion_fee` to the yellow, green and HVFHV datasets from
2025 onward. Extending this build past 2024 means reading a glob in which one
file has a column the others do not.

DuckDB's default multi-file read takes the schema of the first file and reads
every other file into that shape. A new column is therefore **silently dropped**
— no error, no warning, no row-count change, and every data-quality invariant
still passes. That is the failure mode these tests exist to prevent.

Most of these tests build their own Parquet fixtures and do not touch the project
database, so they run standalone and fast. The final group runs against the real
2025 TLC file when it is present (`python scripts/download_tlc.py`) and skips
otherwise, so the suite never depends on a 59 MB download.
"""
from pathlib import Path

import duckdb
import pytest

# Mirrors the read in notebooks/02_silver_build.ipynb. If that changes, change this.
BRONZE_READ_OPTIONS = "filename = true, union_by_name = true"

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
FILE_2024 = RAW / "yellow_tripdata_2024-01.parquet"
FILE_2025 = RAW / "yellow_tripdata_2025-01.parquet"
BUILD_GLOB = (RAW / "yellow_tripdata_2024-*.parquet").as_posix()
BOTH_GLOB = (RAW / "yellow_tripdata_*.parquet").as_posix()


@pytest.fixture
def drifted_files(tmp_path):
    """Two Parquet files: a 2024 one, and a 2025 one that gained a column."""
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    old = tmp_path / "yellow_tripdata_2024-12.parquet"
    new = tmp_path / "yellow_tripdata_2025-01.parquet"
    con.sql(f"""COPY (SELECT 1 AS VendorID, 10.00 AS total_amount)
                TO '{old.as_posix()}' (FORMAT PARQUET)""")
    con.sql(f"""COPY (SELECT 2 AS VendorID, 20.00 AS total_amount,
                             1.50 AS cbd_congestion_fee)
                TO '{new.as_posix()}' (FORMAT PARQUET)""")
    con.close()
    return f"{tmp_path.as_posix()}/yellow_tripdata_*.parquet"


@pytest.fixture
def con():
    connection = duckdb.connect()
    connection.sql("SET enable_progress_bar = false")
    yield connection
    connection.close()


def columns_of(con, sql):
    return {row[0] for row in con.sql(f"DESCRIBE {sql}").fetchall()}


def test_naive_read_silently_drops_a_new_column(con, drifted_files):
    """Characterisation test: this documents the *wrong* behaviour on purpose.

    If a future DuckDB starts raising instead of dropping, this test fails and
    that is a signal worth reading, not a bug to paper over.
    """
    cols = columns_of(con, f"(SELECT * FROM read_parquet('{drifted_files}'))")
    assert "cbd_congestion_fee" not in cols, (
        "DuckDB's default multi-file read no longer drops unmatched columns — "
        "re-read the Bronze schema-drift note in docs/silver-spec.md")


def test_bronze_read_options_preserve_a_new_column(con, drifted_files):
    cols = columns_of(
        con, f"(SELECT * FROM read_parquet('{drifted_files}', {BRONZE_READ_OPTIONS}))")
    assert "cbd_congestion_fee" in cols


def test_rows_predating_the_new_column_get_null_not_zero(con, drifted_files):
    """NULL is the honest value: the 2024 trip had no CBD fee, it did not have a
    fee of zero. Coalescing to 0 here would fabricate a fact."""
    rows = con.sql(f"""
        SELECT VendorID, cbd_congestion_fee
        FROM read_parquet('{drifted_files}', {BRONZE_READ_OPTIONS})
        ORDER BY VendorID""").fetchall()
    assert rows[0][1] is None, "the pre-2025 row should carry NULL, not 0"
    assert float(rows[1][1]) == 1.50


def test_no_rows_are_lost_when_schemas_differ(con, drifted_files):
    assert con.sql(f"""
        SELECT COUNT(*) FROM read_parquet('{drifted_files}', {BRONZE_READ_OPTIONS})
        """).fetchone()[0] == 2


def test_existing_column_totals_are_unaffected_by_the_union(con, drifted_files):
    total = con.sql(f"""
        SELECT SUM(total_amount) FROM read_parquet('{drifted_files}', {BRONZE_READ_OPTIONS})
        """).fetchone()[0]
    assert float(total) == 30.00


def test_a_removed_column_also_survives_the_union(con, tmp_path):
    """Drift is not only additive. If a future file drops a column we depend on,
    the union must still return it as NULL rather than failing the whole read."""
    builder = duckdb.connect()
    builder.sql("SET enable_progress_bar = false")
    builder.sql(f"""COPY (SELECT 1 AS VendorID, 10.00 AS total_amount, 'N' AS store_and_fwd_flag)
                    TO '{(tmp_path / "yellow_tripdata_2024-12.parquet").as_posix()}' (FORMAT PARQUET)""")
    builder.sql(f"""COPY (SELECT 2 AS VendorID, 20.00 AS total_amount)
                    TO '{(tmp_path / "yellow_tripdata_2025-01.parquet").as_posix()}' (FORMAT PARQUET)""")
    builder.close()

    glob = f"{tmp_path.as_posix()}/yellow_tripdata_*.parquet"
    rows = con.sql(f"""
        SELECT VendorID, store_and_fwd_flag
        FROM read_parquet('{glob}', {BRONZE_READ_OPTIONS}) ORDER BY VendorID""").fetchall()
    assert rows[0][1] == "N"
    assert rows[1][1] is None


# ---------------------------------------------------------------------------
# The same behaviour, proved against the real TLC 2025 file rather than
# synthetic fixtures. Skips when the file has not been downloaded.
# ---------------------------------------------------------------------------

real_files = pytest.mark.skipif(
    not (FILE_2024.exists() and FILE_2025.exists()),
    reason="real TLC files absent — run: python scripts/download_tlc.py",
)


def column_set(con, source):
    return {r[0] for r in con.sql(f"DESCRIBE SELECT * FROM {source}").fetchall()}


@real_files
def test_real_2025_file_adds_exactly_one_column(con):
    """Characterises the actual drift: additive only, no renames, no retypes.

    If the TLC ever removes or retypes a column instead, this fails and the
    type contract in docs/silver-spec.md needs revisiting before the window
    is widened.
    """
    c24 = column_set(con, f"'{FILE_2024.as_posix()}'")
    c25 = column_set(con, f"'{FILE_2025.as_posix()}'")
    assert c25 - c24 == {"cbd_congestion_fee"}
    assert c24 - c25 == set(), "a column disappeared — drift is no longer additive"


@real_files
def test_naive_read_of_real_files_loses_the_new_revenue_column(con):
    """The failure this whole ADR exists to prevent, on real data.

    A default read of 2024 + 2025 together returns the 2024 schema and drops
    cbd_congestion_fee entirely. No error, no warning, no row-count change.
    """
    assert "cbd_congestion_fee" not in column_set(con, f"read_parquet('{BOTH_GLOB}')")


@real_files
def test_bronze_options_preserve_the_real_new_column(con):
    assert "cbd_congestion_fee" in column_set(
        con, f"read_parquet('{BOTH_GLOB}', {BRONZE_READ_OPTIONS})")


@real_files
def test_the_dropped_column_carries_real_money(con):
    """Quantifies what the naive read would have deleted, so the risk is a
    number rather than an argument."""
    total = con.sql(f"""
        SELECT SUM(cbd_congestion_fee)
        FROM read_parquet('{BOTH_GLOB}', {BRONZE_READ_OPTIONS})""").fetchone()[0]
    assert total is not None and float(total) > 1_000_000


@real_files
def test_2024_rows_get_null_for_a_column_that_did_not_exist_yet(con):
    """NULL, not zero. A 2024 trip had no CBD fee — it did not have one of zero."""
    non_null_2024 = con.sql(f"""
        SELECT COUNT(*) FROM read_parquet('{BOTH_GLOB}', {BRONZE_READ_OPTIONS})
        WHERE filename LIKE '%2024%' AND cbd_congestion_fee IS NOT NULL""").fetchone()[0]
    assert non_null_2024 == 0


@real_files
def test_the_declared_build_window_is_unaffected_by_the_extra_file(con):
    """The guard that matters most.

    Bronze globs 'yellow_tripdata_2024-*.parquet'. Dropping a 2025 file into
    data/raw/ for drift evidence must not change Silver by one row or one
    column. If this fails, the drift file has leaked into the build window and
    every documented row count is wrong.
    """
    rows = con.sql(f"SELECT COUNT(*) FROM read_parquet('{BUILD_GLOB}')").fetchone()[0]
    assert rows == 9_554_778, "the 2024 build window changed — check the Bronze glob"
    assert "cbd_congestion_fee" not in column_set(
        con, f"read_parquet('{BUILD_GLOB}', {BRONZE_READ_OPTIONS})")
