"""Gold star-schema invariants.

The star itself is unremarkable to build and easy to build wrong. These are the
assertions that would have caught the two real defects found during the build:
an inner join to dim_date that silently dropped 18 trips, and an SCD2 valid_from
set to the start of the data window, which pushed broken-clock trips onto the
unknown zone member.
"""
import pytest

from conftest import require, scalar

GOLD = ("fact_trip", "fact_trip_daily_agg", "dim_date", "dim_time", "dim_zone",
        "dim_vendor", "dim_payment", "dim_ratecode", "dim_weather_band")

MONEY_COLUMNS = ["fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
                 "improvement_surcharge", "congestion_surcharge", "airport_fee",
                 "total_amount"]

SURROGATE_KEYS = {
    "date_sk": ("dim_date", "date_sk"),
    "time_sk": ("dim_time", "time_sk"),
    "pickup_zone_sk": ("dim_zone", "zone_sk"),
    "dropoff_zone_sk": ("dim_zone", "zone_sk"),
    "vendor_sk": ("dim_vendor", "vendor_sk"),
    "payment_sk": ("dim_payment", "payment_sk"),
    "ratecode_sk": ("dim_ratecode", "ratecode_sk"),
    "weather_band_sk": ("dim_weather_band", "weather_band_sk"),
}

UNKNOWN_MEMBERS = [("dim_date", "date_sk"), ("dim_time", "time_sk"),
                   ("dim_zone", "zone_sk"), ("dim_vendor", "vendor_sk"),
                   ("dim_payment", "payment_sk"), ("dim_ratecode", "ratecode_sk"),
                   ("dim_weather_band", "weather_band_sk")]


@pytest.fixture(autouse=True)
def _need_gold(tables):
    require(tables, *GOLD)


def test_grain_is_preserved_from_silver(con, tables):
    require(tables, "silver_trip")
    assert scalar(con, "SELECT COUNT(*) FROM fact_trip") == \
           scalar(con, "SELECT COUNT(*) FROM silver_trip")


def test_trip_sk_is_unique(con):
    assert scalar(con, "SELECT COUNT(*) - COUNT(DISTINCT trip_sk) FROM fact_trip") == 0


def test_trip_id_survived_the_joins(con):
    """If a join fanned out, the business key stops being unique."""
    assert scalar(con, "SELECT COUNT(*) - COUNT(DISTINCT trip_id) FROM fact_trip") == 0


@pytest.mark.parametrize("fk", sorted(SURROGATE_KEYS))
def test_surrogate_key_is_never_null(con, fk):
    assert scalar(con, f"SELECT COUNT(*) FROM fact_trip WHERE {fk} IS NULL") == 0


@pytest.mark.parametrize("fk,target", sorted(SURROGATE_KEYS.items()))
def test_every_foreign_key_resolves(con, fk, target):
    dim, key = target
    assert scalar(con, f"""
        SELECT COUNT(*) FROM fact_trip f
        LEFT JOIN {dim} d ON d.{key} = f.{fk}
        WHERE d.{key} IS NULL""") == 0


@pytest.mark.parametrize("dim,key", UNKNOWN_MEMBERS)
def test_every_dimension_has_an_unknown_member(con, dim, key):
    assert scalar(con, f"SELECT COUNT(*) FROM {dim} WHERE {key} = -1") == 1


@pytest.mark.parametrize("column", MONEY_COLUMNS)
def test_money_is_conserved_from_silver(con, tables, column):
    """The strongest check in the suite. After eight joins including two SCD2
    as-of joins, every money column must still total exactly what Silver had."""
    require(tables, "silver_trip")
    delta = scalar(con, f"""
        SELECT ABS(COALESCE((SELECT SUM({column}) FROM fact_trip), 0)
                 - COALESCE((SELECT SUM({column}) FROM silver_trip), 0))""")
    assert float(delta) < 0.005, f"{column} drifted by {delta}"


def test_exactly_one_current_row_per_zone(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM (
            SELECT location_id FROM dim_zone WHERE is_current
            GROUP BY 1 HAVING COUNT(*) <> 1)""") == 0


def test_scd2_validity_windows_never_overlap(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM dim_zone a JOIN dim_zone b
          ON a.location_id = b.location_id AND a.zone_sk < b.zone_sk
        WHERE a.valid_from < COALESCE(b.valid_to, DATE '9999-12-31')
          AND b.valid_from < COALESCE(a.valid_to, DATE '9999-12-31')""") == 0


def test_scd2_history_is_gapless(con):
    """A closed row's valid_to must be the next version's valid_from."""
    assert scalar(con, """
        SELECT COUNT(*) FROM dim_zone a
        WHERE a.valid_to IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM dim_zone b
                          WHERE b.location_id = a.location_id
                            AND b.valid_from = a.valid_to)""") == 0


def test_every_trip_resolved_a_zone_version_valid_on_its_pickup_date(con):
    """Regression guard: SCD2 valid_from must open at beginning-of-time, not at
    the start of the load window, or broken-clock trips fall off the front."""
    assert scalar(con, """
        SELECT COUNT(*) FROM fact_trip f
        JOIN dim_zone z ON z.zone_sk = f.pickup_zone_sk
        WHERE z.zone_sk <> -1
          AND (CAST(f.pickup_ts AS DATE) < z.valid_from
               OR (z.valid_to IS NOT NULL AND CAST(f.pickup_ts AS DATE) >= z.valid_to))""") == 0


def test_no_trip_falls_back_to_the_unknown_zone(con):
    """Every location id exists in the lookup, so a fallback here means the
    as-of join window is wrong — not that the data is dirty."""
    assert scalar(con, "SELECT COUNT(*) FROM fact_trip WHERE pickup_zone_sk = -1") == 0


def test_aggregate_reconciles_to_the_detail_fact(con):
    """An aggregate that can drift is worse than no aggregate."""
    assert scalar(con, "SELECT SUM(trip_count) FROM fact_trip_daily_agg") == \
           scalar(con, "SELECT COUNT(*) FROM fact_trip")
    for column in ("total_amount", "tip_amount", "fare_amount"):
        delta = scalar(con, f"""
            SELECT ABS((SELECT SUM({column}) FROM fact_trip_daily_agg)
                     - (SELECT SUM({column}) FROM fact_trip))""")
        assert float(delta) < 0.005, f"aggregate {column} drifted by {delta}"


def test_dimensions_carry_every_code_observed_in_the_data(con, tables):
    """Codes outside the TLC dictionary exist (vendor 6, payment 0, ratecode 99).
    A dimension that omits one turns a LEFT join into a silent quality problem."""
    require(tables, "silver_trip")
    for source_col, dim, dim_col in (("vendor_id", "dim_vendor", "vendor_id"),
                                     ("payment_type", "dim_payment", "payment_type"),
                                     ("ratecode_id", "dim_ratecode", "ratecode_id")):
        missing = scalar(con, f"""
            SELECT COUNT(*) FROM (SELECT DISTINCT {source_col} AS v FROM silver_trip
                                  WHERE {source_col} IS NOT NULL) s
            WHERE NOT EXISTS (SELECT 1 FROM {dim} d WHERE d.{dim_col} = s.v)""")
        assert missing == 0, f"{dim} is missing {missing} code(s) present in the data"


def test_dim_date_is_gapless_across_the_modelled_year(con):
    """Time intelligence breaks on a calendar with holes."""
    assert scalar(con, "SELECT COUNT(*) FROM dim_date WHERE date_sk <> -1") == 366  # 2024 is a leap year
    assert scalar(con, """
        SELECT COUNT(*) FROM (
            SELECT CAST(range AS DATE) AS d
            FROM range(DATE '2024-01-01', DATE '2025-01-01', INTERVAL 1 DAY)) e
        WHERE NOT EXISTS (SELECT 1 FROM dim_date x WHERE x.date = e.d)""") == 0


def test_dim_time_covers_every_hour(con):
    assert scalar(con, "SELECT COUNT(*) FROM dim_time WHERE time_sk <> -1") == 24
    assert scalar(con, """
        SELECT COUNT(*) FROM dim_time WHERE time_sk <> -1 AND hour NOT BETWEEN 0 AND 23""") == 0
