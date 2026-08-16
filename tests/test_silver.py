"""Silver invariants, as a regression suite.

These are the same assertions that run inside notebooks/02_silver_build.ipynb.
They live here as well so a change can be checked without executing a notebook —
and so CI can run them. The notebook proves the build; this proves it stayed
proved.

Every test name states the property, not the mechanism.
"""
import pytest

from conftest import PERIOD_END, PERIOD_START, require, scalar

SILVER = ("silver_trip", "silver_trip_quarantine", "silver_zone")

# The flag catalogue is a contract. If a flag is renamed or dropped, downstream
# Gold booleans and the data-quality report break silently — so pin it here.
EXPECTED_FLAGS = {
    "NULL_BLOCK", "ZERO_PASSENGERS", "NEGATIVE_FARE", "NEGATIVE_TOTAL",
    "ZERO_DISTANCE", "UNKNOWN_VENDOR", "UNKNOWN_RATECODE", "UNKNOWN_PAYMENT",
    "NON_PLACE_ZONE", "TOTAL_MISMATCH", "OUT_OF_PERIOD",
}
QUARANTINE_FLAGS = {"IMPOSSIBLE_DURATION", "EXCESSIVE_DURATION", "IMPOSSIBLE_DISTANCE"}


@pytest.fixture(autouse=True)
def _need_silver(tables):
    require(tables, *SILVER)


def test_trip_id_is_unique(con):
    assert scalar(con, "SELECT COUNT(*) - COUNT(DISTINCT trip_id) FROM silver_trip") == 0


def test_no_trip_appears_in_both_clean_and_quarantine(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip s
        JOIN silver_trip_quarantine q USING (trip_id)""") == 0


def test_every_quarantined_row_carries_a_reason(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip_quarantine
        WHERE quarantine_flags IS NULL OR len(quarantine_flags) = 0""") == 0


def test_dq_flags_is_never_null(con):
    """An empty array means clean. NULL means the build forgot to decide."""
    assert scalar(con, "SELECT COUNT(*) FROM silver_trip WHERE dq_flags IS NULL") == 0


def test_no_clean_row_breaks_a_quarantine_rule(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip
        WHERE dropoff_ts <= pickup_ts
           OR trip_duration_min > 720
           OR trip_distance > 200""") == 0


def test_partition_date_always_derives_from_pickup(con):
    """Never from the filename. The March file contains April and 2002 rows."""
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip
        WHERE partition_date <> CAST(pickup_ts AS DATE)""") == 0


def test_pickup_hour_is_in_range(con):
    assert scalar(con,
                  "SELECT COUNT(*) FROM silver_trip WHERE pickup_hour NOT BETWEEN 0 AND 23") == 0


def test_money_columns_are_never_null(con):
    """Bronze had a value for every one of these; Silver must not have lost it."""
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip
        WHERE fare_amount IS NULL OR total_amount IS NULL OR tip_amount IS NULL
           OR extra IS NULL OR mta_tax IS NULL OR tolls_amount IS NULL
           OR improvement_surcharge IS NULL""") == 0


def test_waterfall_identity_holds(con):
    """component_sum + total_residual = total_amount, by construction and in fact."""
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip
        WHERE component_sum + total_residual <> total_amount""") == 0


def test_full_fare_waterfall_is_present(con):
    """Regression guard: an earlier build carried only fare and total, which made
    tip analysis and total reconciliation impossible."""
    cols = {r[0] for r in con.sql("DESCRIBE silver_trip").fetchall()}
    for component in ("fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
                      "improvement_surcharge", "congestion_surcharge", "airport_fee",
                      "total_amount", "component_sum", "total_residual"):
        assert component in cols, f"{component} missing from silver_trip"


def test_every_location_id_resolves_to_a_zone(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip s
        WHERE NOT EXISTS (SELECT 1 FROM silver_zone z WHERE z.location_id = s.pu_location_id)
           OR NOT EXISTS (SELECT 1 FROM silver_zone z WHERE z.location_id = s.do_location_id)
        """) == 0


def test_flag_vocabulary_matches_the_contract(con):
    observed = {r[0] for r in con.sql(
        "SELECT DISTINCT flag FROM silver_trip, UNNEST(dq_flags) AS t(flag)").fetchall()}
    assert observed <= EXPECTED_FLAGS, f"undocumented flag(s): {observed - EXPECTED_FLAGS}"


def test_quarantine_vocabulary_matches_the_contract(con):
    observed = {r[0] for r in con.sql(
        "SELECT DISTINCT flag FROM silver_trip_quarantine, "
        "UNNEST(quarantine_flags) AS t(flag)").fetchall()}
    assert observed <= QUARANTINE_FLAGS, f"undocumented flag(s): {observed - QUARANTINE_FLAGS}"


def test_out_of_period_rows_are_flagged_not_hidden(con):
    """Rows outside the declared window are kept, routed by true date, and flagged."""
    unflagged = scalar(con, f"""
        SELECT COUNT(*) FROM silver_trip
        WHERE (partition_date < DATE '{PERIOD_START}' OR partition_date > DATE '{PERIOD_END}')
          AND NOT list_contains(dq_flags, 'OUT_OF_PERIOD')""")
    assert unflagged == 0


def test_zero_passenger_rows_map_to_null_and_are_flagged(con):
    """0 means 'driver did not enter one', not zero people. The flag must be read
    from the raw column, so ZERO_PASSENGERS and a NULL passenger_count coexist."""
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip
        WHERE list_contains(dq_flags, 'ZERO_PASSENGERS') AND passenger_count IS NOT NULL""") == 0


def test_null_block_and_zero_passengers_are_distinct_populations(con):
    """Computing NULL_BLOCK after the 0 -> NULL mapping once inflated it by ~106k
    rows. The two flags must never appear on the same row."""
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_trip
        WHERE list_contains(dq_flags, 'NULL_BLOCK')
          AND list_contains(dq_flags, 'ZERO_PASSENGERS')""") == 0


def test_quarantine_rate_stays_negligible(con):
    """A guard, not a target. If a code change starts quarantining percent-scale
    volumes, that is a bug in the rules, not a discovery about the data."""
    clean = scalar(con, "SELECT COUNT(*) FROM silver_trip")
    quarantined = scalar(con, "SELECT COUNT(*) FROM silver_trip_quarantine")
    rate = quarantined / (clean + quarantined)
    assert rate < 0.01, f"quarantine rate {rate:.3%} — expected well under 1%"


def test_dq_results_covers_every_month_in_the_period(con, tables):
    require(tables, "dq_results")
    months = scalar(con, "SELECT COUNT(DISTINCT partition_month) FROM dq_results")
    assert months >= 3, "dq_results should carry one row set per month of the window"
