# Testing

**Suite:** `tests/` · **Runner:** pytest · **Config:** `pytest.ini`
**Created:** 2026-08-15

```bash
pytest              # 85 tests, ~3 seconds
pytest -v           # named assertions, useful as a spec
pytest tests/test_schema_drift.py   # runs standalone, no database needed
```

## What the suite is for

The notebooks assert their invariants inline and stop on failure. That proves the
build was correct **at build time**. The pytest suite proves it is *still*
correct without re-executing three notebooks and ten minutes of compute — and it
is what a CI pipeline will run in Phase 8.

**The notebooks build. The tests verify. Neither does the other's job:** the
suite is read-only and never creates a table.

## Layout

| File | Tests | Covers |
|---|---:|---|
| `conftest.py` | — | read-only session connection, skip-if-missing fixtures |
| `test_silver.py` | 18 | S1–S12 plus the flag vocabulary contract |
| `test_gold.py` | 45 | G1–G12, parametrised across 8 FKs and 9 money columns |
| `test_weather.py` | 11 | W1–W7 plus the DST offset assertions |
| `test_schema_drift.py` | 12 | Bronze read behaviour when a column appears or disappears — 6 on synthetic fixtures, 6 on the real 2025 TLC file |

Two independent skip conditions, so the suite never fails for a missing input:

- **No database** → the Silver/Gold/weather tests skip with a message telling you
  to run notebooks 02, 04 and 03.
- **No 2025 TLC file** → the six real-data drift tests skip, pointing at
  `python scripts/download_tlc.py`. The six synthetic ones always run.

## The four tests that matter most

Everything else is a guard. These four encode a defect that actually occurred.

**`test_gold.py::test_money_is_conserved_from_silver`** — parametrised over all
nine money columns. After eight joins including two SCD2 as-of joins, every
column must total exactly what Silver had. Row counts catch dropped rows; only
this catches a join that fans out *and* drops rows in offsetting amounts.

**`test_weather.py::test_the_offset_switches_on_the_dst_boundary`** — asserts the
UTC offset is 5 hours in January and 4 in late March. It deliberately does *not*
assert a fixed value: a rewrite that reintroduces a constant offset would pass
every row-count check in this repo, and this is the only thing that catches it
(ADR-008).

**`test_schema_drift.py::test_naive_read_silently_drops_a_new_column`** — a
*characterisation* test. It asserts the wrong behaviour on purpose, to document
it. If a future DuckDB starts raising instead of dropping, this test fails and
that failure is a signal worth reading, not a bug to paper over (ADR-009). Its
real-data twin quantifies the stake: the naive read discards **$1,679,956.50** of
`cbd_congestion_fee` in a single month.

**`test_schema_drift.py::test_the_declared_build_window_is_unaffected_by_the_extra_file`**
— the scope guard. A 2025 file lives in `data/raw/` as drift evidence, but Bronze
globs `yellow_tripdata_2024-*`. This asserts Silver still sees exactly 9,554,778
rows and 19 columns. **Drift evidence must never become a silent scope change**,
because widening the window alters every documented row count in the repo.

**`test_silver.py::test_null_block_and_zero_passengers_are_distinct_populations`**
— computing `NULL_BLOCK` after the `0 → NULL` passenger mapping once inflated it
by ~106k rows. The bug looked exactly like a real finding, which is why it needs
a test rather than a comment.

## Contracts pinned by tests

Some tests exist to make a change *loud* rather than to catch a bug:

- **The flag vocabulary.** `EXPECTED_FLAGS` in `test_silver.py` lists all eleven
  keep-flags. Adding a flag without updating the spec fails the suite.
- **Dimension completeness.** Every code observed in `silver_trip` must exist in
  its dimension. If the TLC introduces a new vendor or payment code, the test
  fails before a report silently sends those rows to the unknown member.
- **The full fare waterfall.** A regression guard: the original Silver carried
  only `fare_amount` and `total_amount`, and no invariant noticed.
- **Bronze read options.** `BRONZE_READ_OPTIONS` mirrors the notebook. If they
  diverge, the drift tests are testing the wrong thing — noted in the file.

## Deliberate non-goals

- **No fixtures of real trip data.** The suite runs against the built database.
  Small synthetic fixtures would pass while the real build was broken.
- **No performance assertions.** DuckDB timings say nothing about Spark; local
  performance claims are provisional until Phase 6a (ADR-002).
- **No tests of the notebooks' prose.** The narrative is reviewed, not asserted.

## Phase 8 — CI

The suite is designed to run headless in GitHub Actions. The blocker is that the
database is 3.5 GB and gitignored, so CI will need either a build step (download
three Parquet files, execute notebooks 02–04) or a small committed fixture
database. `test_schema_drift.py` needs neither and can run in CI today.
