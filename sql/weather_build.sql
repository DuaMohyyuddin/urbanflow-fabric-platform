-- ============================================================================
-- Weather build — Open-Meteo Historical Archive, NYC
--
-- Dialect: DuckDB. Extracted from notebooks/04_weather_build.ipynb.
-- The fetch and the UTC -> local conversion are Python (see the notebook); this
-- file covers everything from the landed payload onward.
--
-- Outputs:
--   bronze_weather          parsed hourly payload, local + UTC timestamps
--   silver_weather_hourly   typed, gap-checked, banded
--
-- ---------------------------------------------------------------------------
-- THE TIMEZONE RULE — read this before changing anything here.
--
-- Trip timestamps are local NYC wall-clock with no offset. Weather must be on
-- the same basis or every join is wrong by 4-5 hours, and wrong invisibly: the
-- numbers still add up, they are just attached to the wrong hour.
--
-- Open-Meteo's `timezone=America/New_York` DOES NOT DO THIS. It applies one
-- fixed UTC offset to the whole requested range instead of switching at the DST
-- boundary. Ask for Jan-Mar 2024 and every hour is labelled UTC-4, even though
-- New York was on UTC-5 until 10 March — so 1 January to 9 March, about two
-- thirds of the window, would be shifted one hour late. It also returns a
-- 24-hour day on 2024-03-10, which had 23 hours.
--
-- Therefore: FETCH UTC, CONVERT LOCALLY against the IANA timezone database.
-- Verified by tests/test_weather.py::test_the_offset_switches_on_the_dst_boundary.
-- See ADR-008.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. bronze_weather — the landed payload, typed.
--    observed_ts is naive New York wall-clock (converted in Python from UTC).
--    observed_ts_utc is retained for audit: it is the unambiguous source value.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE bronze_weather AS
SELECT
    CAST(time AS TIMESTAMP)                    AS observed_ts,
    CAST(observed_ts_utc AS TIMESTAMP)         AS observed_ts_utc,
    CAST(temperature_2m AS DECIMAL(6,2))       AS temp_f,
    CAST(apparent_temperature AS DECIMAL(6,2)) AS feels_like_f,
    CAST(relative_humidity_2m AS INTEGER)      AS humidity_pct,
    CAST(precipitation AS DECIMAL(6,3))        AS precipitation_in,
    CAST(rain AS DECIMAL(6,3))                 AS rain_in,
    CAST(snowfall AS DECIMAL(6,3))             AS snowfall_in,
    CAST(wind_speed_10m AS DECIMAL(6,2))       AS wind_mph,
    CAST(weather_code AS INTEGER)              AS wmo_code
FROM wx_raw;   -- registered from the converted pandas frame

-- ----------------------------------------------------------------------------
-- 2. silver_weather_hourly — typed and banded.
--    The bands are the contract: thresholds are defined HERE, once, and every
--    downstream measure inherits them instead of inventing its own.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE silver_weather_hourly AS
SELECT
    CAST(observed_ts AS DATE)         AS weather_date,
    EXTRACT(hour FROM observed_ts)    AS weather_hour,
    observed_ts,                       -- naive NYC wall-clock, conformed to trips
    observed_ts_utc,                   -- audit trail
    temp_f, feels_like_f, humidity_pct,
    precipitation_in, rain_in, snowfall_in, wind_mph, wmo_code,

    CASE WHEN temp_f <  32 THEN 'Freezing'
         WHEN temp_f <  50 THEN 'Cold'
         WHEN temp_f <  70 THEN 'Mild'
         WHEN temp_f <  85 THEN 'Warm'
         ELSE 'Hot' END                                  AS temp_band,

    CASE WHEN precipitation_in <= 0     THEN 'Dry'
         WHEN precipitation_in <  0.10  THEN 'Light'
         WHEN precipitation_in <  0.30  THEN 'Moderate'
         ELSE 'Heavy' END                                AS precip_band,

    -- WMO 4677 codes, collapsed to what an ops manager would actually say
    CASE WHEN wmo_code = 0            THEN 'Clear'
         WHEN wmo_code IN (1,2,3)     THEN 'Cloudy'
         WHEN wmo_code IN (45,48)     THEN 'Fog'
         WHEN wmo_code IN (51,53,55,56,57) THEN 'Drizzle'
         WHEN wmo_code IN (61,63,65,66,67,80,81,82) THEN 'Rain'
         WHEN wmo_code IN (71,73,75,77,85,86) THEN 'Snow'
         WHEN wmo_code IN (95,96,99)  THEN 'Thunderstorm'
         ELSE 'Unknown' END                              AS condition,

    (precipitation_in > 0)                               AS is_precipitating,
    (snowfall_in > 0)                                    AS is_snowing,
    (wind_mph >= 25)                                     AS is_windy
FROM bronze_weather;

-- ============================================================================
-- Invariants. Mirrored as a regression suite in tests/test_weather.py.
--
--   W1  one row per hour, no duplicates
--   W2  at most one missing hour, and only the DST jump (2024-03-10 02:00)
--   W3  every hour has a temperature and a condition
--   W4  no unmapped WMO codes (an unmapped code becomes 'Unknown' and pollutes
--       the band dimension silently)
--   W5  banding is internally consistent (Dry means zero precipitation)
--   W6  weather covers every in-period trip hour
--   W7  the join cannot fan out — one observation per (date, hour)
--
-- Expected row count: 91 days x 24 hours - 1 DST hour = 2,183.
-- A completeness check that does not understand daylight saving reports a false
-- failure every spring and a false pass every autumn.
--
-- KNOWN LIMITATIONS, recorded rather than hidden:
--   * One location (Central Park) stands in for all 265 zones. Roughly true for
--     temperature, much less true for precipitation.
--   * Hourly grain cannot resolve a 20-minute squall.
--   * Weather is a plausible demand driver and a necessary control variable —
--     not a proven one. Uncontrolled, rainy hours look busiest; holding daypart
--     constant, adverse hours are quieter. Phase 7 settles it.
-- ============================================================================
