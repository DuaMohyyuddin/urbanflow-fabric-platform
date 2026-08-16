"""Weather ingestion and time-conformance tests.

The important one is test_dst_hour_does_not_exist. Open-Meteo's archive applies a
single fixed UTC offset to a whole request range rather than switching at the DST
boundary, so asking it for New York local time silently shifts January and
February by an hour. The build fetches UTC and converts against the IANA
database; this test is what stops that regressing.
"""
import pytest

from conftest import require, scalar

# 2024-03-10 02:00 America/New_York does not exist — the clocks went 01:59 -> 03:00.
DST_GAP_HOUR = "2024-03-10 02:00:00"


@pytest.fixture(autouse=True)
def _need_weather(tables):
    require(tables, "silver_weather_hourly")


def test_one_row_per_hour(con):
    assert scalar(con, """
        SELECT COUNT(*) - COUNT(DISTINCT observed_ts) FROM silver_weather_hourly""") == 0


def test_dst_hour_does_not_exist(con):
    """If this fails, the series is on a fixed offset, not on local time, and
    every weather-to-trip join is wrong by an hour for most of the window."""
    assert scalar(con, f"""
        SELECT COUNT(*) FROM silver_weather_hourly
        WHERE observed_ts = TIMESTAMP '{DST_GAP_HOUR}'""") == 0


def test_the_only_missing_hour_is_the_dst_gap(con):
    assert scalar(con, f"""
        WITH expected AS (
            SELECT CAST(range AS TIMESTAMP) AS ts
            FROM range(TIMESTAMP '2024-01-01 00:00:00',
                       TIMESTAMP '2024-04-01 00:00:00', INTERVAL 1 HOUR))
        SELECT COUNT(*) FROM expected e
        WHERE ts <> TIMESTAMP '{DST_GAP_HOUR}'
          AND NOT EXISTS (SELECT 1 FROM silver_weather_hourly w WHERE w.observed_ts = e.ts)
        """) == 0


def test_local_and_utc_timestamps_differ_by_a_real_offset(con):
    """EST is UTC-5, EDT is UTC-4. Any other offset means the conversion is wrong."""
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_weather_hourly
        WHERE date_diff('hour', observed_ts, observed_ts_utc) NOT IN (4, 5)""") == 0


def test_the_offset_switches_on_the_dst_boundary(con):
    """Before 10 March New York is UTC-5; after, UTC-4. A constant offset across
    the whole quarter is precisely the bug this build exists to avoid."""
    january = scalar(con, """
        SELECT DISTINCT date_diff('hour', observed_ts, observed_ts_utc)
        FROM silver_weather_hourly WHERE weather_date = DATE '2024-01-15'""")
    late_march = scalar(con, """
        SELECT DISTINCT date_diff('hour', observed_ts, observed_ts_utc)
        FROM silver_weather_hourly WHERE weather_date = DATE '2024-03-20'""")
    assert january == 5, f"January should be UTC-5, got UTC-{january}"
    assert late_march == 4, f"late March should be UTC-4, got UTC-{late_march}"


def test_every_hour_has_a_temperature_and_a_condition(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_weather_hourly
        WHERE temp_f IS NULL OR condition IS NULL
           OR temp_band IS NULL OR precip_band IS NULL""") == 0


def test_no_unmapped_wmo_codes(con):
    """An unmapped code becomes 'Unknown' and quietly pollutes the band dimension."""
    assert scalar(con,
                  "SELECT COUNT(*) FROM silver_weather_hourly WHERE condition = 'Unknown'") == 0


def test_banding_is_internally_consistent(con):
    assert scalar(con, """
        SELECT COUNT(*) FROM silver_weather_hourly
        WHERE (precip_band = 'Dry') <> (precipitation_in <= 0)""") == 0


def test_weather_covers_every_in_period_trip_hour(con, tables):
    require(tables, "silver_trip")
    assert scalar(con, """
        SELECT COUNT(*) FROM (
            SELECT DISTINCT partition_date, pickup_hour FROM silver_trip
            WHERE partition_date BETWEEN DATE '2024-01-01' AND DATE '2024-03-31') t
        WHERE NOT EXISTS (SELECT 1 FROM silver_weather_hourly w
                          WHERE w.weather_date = t.partition_date
                            AND w.weather_hour = t.pickup_hour)""") == 0


def test_the_weather_join_cannot_fan_out(con):
    """One observation per (date, hour) — otherwise the join multiplies trips."""
    assert scalar(con, """
        SELECT COUNT(*) FROM (
            SELECT weather_date, weather_hour FROM silver_weather_hourly
            GROUP BY 1, 2 HAVING COUNT(*) > 1)""") == 0


def test_weather_band_dimension_covers_every_observed_combination(con, tables):
    require(tables, "dim_weather_band")
    assert scalar(con, """
        SELECT COUNT(*) FROM (
            SELECT DISTINCT temp_band, precip_band, condition FROM silver_weather_hourly) s
        WHERE NOT EXISTS (
            SELECT 1 FROM dim_weather_band b
            WHERE b.temp_band = s.temp_band AND b.precip_band = s.precip_band
              AND b.condition = s.condition)""") == 0
