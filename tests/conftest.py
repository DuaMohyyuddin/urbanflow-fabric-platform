"""Shared fixtures for the UrbanFlow data tests.

The suite runs against the built DuckDB database, read-only. It does not build
anything: the notebooks build, the tests verify. If the database is missing the
whole suite skips with a clear message rather than failing noisily.

Run from the repo root:  pytest -q
"""
from pathlib import Path

import duckdb
import pytest

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "urbanflow.duckdb"

# Declared build period. Every "in period" assertion refers to this, not to a
# filename — the March file contains April rows and rows dated 2002 (Silver Q4).
PERIOD_START = "2024-01-01"
PERIOD_END = "2024-03-31"


@pytest.fixture(scope="session")
def con():
    if not DB_PATH.exists():
        pytest.skip(f"{DB_PATH} not found — run notebooks 02, 03 and 04 first")
    connection = duckdb.connect(str(DB_PATH), read_only=True)
    connection.sql("SET enable_progress_bar = false")
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def tables(con):
    return {r[0] for r in con.sql("SHOW TABLES").fetchall()}


def scalar(con, sql):
    """Run a query expected to return exactly one value."""
    return con.sql(sql).fetchone()[0]


def require(tables, *names):
    """Skip a test whose input table has not been built yet."""
    missing = [n for n in names if n not in tables]
    if missing:
        pytest.skip(f"missing table(s): {', '.join(missing)}")
