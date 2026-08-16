-- ============================================================================
-- Gold build — NYC TLC yellow taxi, Kimball star schema
--
-- Dialect: DuckDB. Extracted from notebooks/03_gold_build.ipynb, which is the
-- source of truth and carries the invariant output.
-- Intended to port to Fabric Warehouse / Spark SQL in Phase 6a. Divergence
-- points are marked PORT NOTE inline.
--
-- Star:
--   fact_trip            one row per trip_id (grain = silver_trip)
--   fact_trip_daily_agg  date x pickup zone x ratecode
--   dim_date             generated calendar + unknown member
--   dim_time             hour of day + daypart + unknown member
--   dim_zone             SCD2, as-of joined on pickup date
--   dim_vendor           static, includes undocumented code 6
--   dim_payment          static, TLC payment_type codes + flex fare (0)
--   dim_ratecode         static, TLC rate codes + 99
--   dim_weather_band     conformed on (date, hour)
--
-- Every dimension carries an unknown member at sk = -1 (ADR-005). Every fact
-- join is a LEFT join. Codes outside the TLC dictionary exist in every
-- categorical column, so an inner join would silently delete rows.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. dim_date — generated, not sourced. A full calendar year even though trips
--    span one quarter, because time-intelligence measures break on a calendar
--    with holes.
--    PORT NOTE: range(DATE, DATE, INTERVAL) is DuckDB. Spark SQL is
--    sequence(start, stop, interval) then explode.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_date AS
WITH days AS (
    SELECT CAST(range AS DATE) AS date
    FROM range(DATE '2024-01-01', DATE '2025-01-01', INTERVAL 1 DAY)
)
SELECT
    CAST(strftime(date, '%Y%m%d') AS INTEGER) AS date_sk,
    date,
    EXTRACT(year    FROM date)   AS year,
    EXTRACT(quarter FROM date)   AS quarter,
    EXTRACT(month   FROM date)   AS month,
    strftime(date, '%B')         AS month_name,
    strftime(date, '%Y-%m')      AS year_month,
    EXTRACT(day     FROM date)   AS day_of_month,
    EXTRACT(dayofweek FROM date) AS day_of_week,          -- 0 = Sunday
    strftime(date, '%A')         AS day_name,
    (EXTRACT(dayofweek FROM date) IN (0, 6)) AS is_weekend,
    FALSE AS is_us_holiday
FROM days;

-- Actual federal holiday dates, not the observed weekday. Demand moves on the
-- real day; nobody changes travel plans because a holiday is observed Monday.
UPDATE dim_date SET is_us_holiday = TRUE WHERE date IN (
    DATE '2024-01-01', DATE '2024-01-15', DATE '2024-02-19', DATE '2024-05-27',
    DATE '2024-06-19', DATE '2024-07-04', DATE '2024-09-02', DATE '2024-10-14',
    DATE '2024-11-11', DATE '2024-11-28', DATE '2024-12-25');

-- Unknown member: 18 trips are dated 2002, 2008 and 2009 (vendor clock errors).
-- An inner join to dim_date dropped exactly these in an earlier build.
INSERT INTO dim_date VALUES
(-1, NULL, NULL, NULL, NULL, 'Unknown', 'Unknown', NULL, NULL, 'Unknown', FALSE, FALSE);

-- ----------------------------------------------------------------------------
-- 2. dim_time — hour of day. Pickups swing from 58k at 04:00 to 691k at 18:00,
--    a 12x range: hour is the axis the operational story is told on, not a
--    detail of the date. Hour grain, not minute — nothing here varies
--    meaningfully at the minute and 1,440 rows is a dimension nobody slices.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_time AS
SELECT
    hour AS time_sk,
    hour,
    printf('%02d:00', hour) AS hour_label,
    CASE
        WHEN hour BETWEEN 0  AND 5  THEN 'Overnight'
        WHEN hour BETWEEN 6  AND 9  THEN 'AM Peak'
        WHEN hour BETWEEN 10 AND 15 THEN 'Midday'
        WHEN hour BETWEEN 16 AND 19 THEN 'PM Peak'
        ELSE 'Evening' END AS daypart,
    (hour BETWEEN 6 AND 9 OR hour BETWEEN 16 AND 19) AS is_peak
FROM (SELECT CAST(range AS INTEGER) AS hour FROM range(0, 24));

INSERT INTO dim_time VALUES (-1, NULL, 'Unknown', 'Unknown', FALSE);

-- ----------------------------------------------------------------------------
-- 3. Static dimensions. Three rules applied identically to all three:
--    every code OBSERVED in the data gets a row (including undocumented ones),
--    every code gets a readable name, and every dimension gets an unknown
--    member. Business rules live here as attributes — is_tip_measurable and
--    is_airport — so a measure filters one column instead of copy-pasting a
--    magic number into fifteen DAX expressions.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_vendor AS
SELECT * FROM (VALUES
    (-1, CAST(NULL AS INTEGER), 'Unknown / not provided', FALSE),
    ( 1, 1,    'Creative Mobile Technologies', TRUE),
    ( 2, 2,    'Curb Mobility / VeriFone',     TRUE),
    ( 6, 6,    'Undocumented vendor code 6',   FALSE)
) AS t(vendor_sk, vendor_id, vendor_name, is_documented);

CREATE OR REPLACE TABLE dim_payment AS
SELECT * FROM (VALUES
    (-1, CAST(NULL AS INTEGER), 'Unknown / not provided', FALSE, FALSE),
    ( 0, 0,    'Flex fare',              FALSE, FALSE),
    ( 1, 1,    'Credit card',            TRUE,  TRUE),
    ( 2, 2,    'Cash',                   TRUE,  FALSE),
    ( 3, 3,    'No charge',              FALSE, FALSE),
    ( 4, 4,    'Dispute',                FALSE, FALSE),
    ( 5, 5,    'Unknown',                FALSE, FALSE),
    ( 6, 6,    'Voided trip',            FALSE, FALSE)
) AS t(payment_sk, payment_type, payment_name, is_revenue_bearing, is_tip_measurable);

CREATE OR REPLACE TABLE dim_ratecode AS
SELECT * FROM (VALUES
    (-1, CAST(NULL AS INTEGER), 'Unknown / not provided', FALSE, 'Unknown'),
    ( 1, 1,    'Standard rate',            FALSE, 'Street hail'),
    ( 2, 2,    'JFK flat fare',            TRUE,  'Airport'),
    ( 3, 3,    'Newark',                   TRUE,  'Airport'),
    ( 4, 4,    'Nassau / Westchester',     FALSE, 'Out of city'),
    ( 5, 5,    'Negotiated fare',          FALSE, 'Negotiated'),
    ( 6, 6,    'Group ride',               FALSE, 'Street hail'),
    (99, 99,   'Unknown (TLC code 99)',    FALSE, 'Unknown')
) AS t(ratecode_sk, ratecode_id, ratecode_name, is_airport, service_segment);

-- ----------------------------------------------------------------------------
-- 4. dim_zone — SCD2, role-playing, and the non-place attribute.
--
--    valid_from opens at 1900-01-01, NOT at the start of the load window. Set it
--    to the first day of the data and every trip with a broken vendor clock
--    falls off the front of the validity window and silently loses its zone to
--    the unknown member. That happened, and cost 18 rows.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_zone AS
SELECT
    ROW_NUMBER() OVER (ORDER BY location_id) AS zone_sk,
    location_id, borough, zone, service_zone, is_real_place, row_hash,
    DATE '1900-01-01'  AS valid_from,
    CAST(NULL AS DATE) AS valid_to,
    TRUE               AS is_current
FROM silver_zone;

INSERT INTO dim_zone VALUES
(-1, -1, 'Unknown', 'Unknown', 'Unknown', FALSE, md5('unknown'), DATE '1900-01-01', NULL, TRUE);

-- ----------------------------------------------------------------------------
-- 4b. SCD2 merge — rowhash change detection.
--     The TLC zone lookup is effectively static, so a synthetic change is
--     injected to prove the mechanism works. That is stated openly rather than
--     pretending zone churn is a real operational problem.
--     PORT NOTE: DuckDB needs UPDATE then INSERT. Fabric Delta does this as a
--     single MERGE INTO ... WHEN MATCHED / WHEN NOT MATCHED, which is atomic —
--     the two-step version can leave half-applied state if it fails between them.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TEMP TABLE zone_incoming_hashed AS
SELECT location_id, borough, zone,
       CASE WHEN location_id = 1 THEN 'Airports (updated)' ELSE service_zone END AS service_zone,
       is_real_place,
       md5(concat_ws('|', COALESCE(borough,''), COALESCE(zone,''),
           COALESCE(CASE WHEN location_id = 1 THEN 'Airports (updated)'
                    ELSE service_zone END,''))) AS row_hash
FROM dim_zone WHERE is_current AND location_id <> -1;

-- close changed current rows
UPDATE dim_zone
SET valid_to = DATE '2024-06-01', is_current = FALSE
WHERE is_current AND location_id IN (
    SELECT i.location_id FROM zone_incoming_hashed i
    JOIN dim_zone d ON i.location_id = d.location_id AND d.is_current
    WHERE i.row_hash <> d.row_hash);

-- insert new versions with fresh surrogate keys
INSERT INTO dim_zone
SELECT (SELECT MAX(zone_sk) FROM dim_zone) + ROW_NUMBER() OVER (ORDER BY i.location_id),
       i.location_id, i.borough, i.zone, i.service_zone, i.is_real_place, i.row_hash,
       DATE '2024-06-01', CAST(NULL AS DATE), TRUE
FROM zone_incoming_hashed i
WHERE EXISTS (SELECT 1 FROM dim_zone d WHERE d.location_id = i.location_id
                AND d.valid_to = DATE '2024-06-01')
  AND NOT EXISTS (SELECT 1 FROM dim_zone c WHERE c.location_id = i.location_id AND c.is_current);

-- ----------------------------------------------------------------------------
-- 5. dim_weather_band — the conformed dimension.
--    Weather has no trip key and no zone key; it joins on (date, hour) alone.
--    Gold carries CONDITIONS, not temperatures: nobody slices a report by
--    37.4 F. Banding thresholds live in silver_weather_hourly so they are
--    defined once. See sql/weather_build.sql and ADR-008.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_weather_band AS
SELECT
    ROW_NUMBER() OVER (ORDER BY temp_band, precip_band, condition) AS weather_band_sk,
    temp_band, precip_band, condition,
    temp_band || ' / ' || precip_band || ' / ' || condition AS band_label,
    (precip_band IN ('Moderate', 'Heavy')
     OR condition IN ('Snow', 'Thunderstorm')
     OR temp_band = 'Freezing')                            AS is_adverse,
    observed_hours
FROM (
    SELECT temp_band, precip_band, condition, COUNT(*) AS observed_hours
    FROM silver_weather_hourly GROUP BY 1, 2, 3
);

INSERT INTO dim_weather_band VALUES
(-1, 'Unknown', 'Unknown', 'Unknown', 'Unknown / no observation', FALSE, 0);

-- The bridge: a view, not a table. It carries no meaning of its own and exists
-- only to resolve the fact's foreign key from (date, hour) to a band.
CREATE OR REPLACE VIEW weather_hour_band AS
SELECT w.weather_date, w.weather_hour, b.weather_band_sk
FROM silver_weather_hourly w
JOIN dim_weather_band b
  ON b.temp_band = w.temp_band AND b.precip_band = w.precip_band
 AND b.condition = w.condition;

-- ----------------------------------------------------------------------------
-- 6. fact_trip — grain = one row per trip_id.
--    Eight surrogate keys, all LEFT joined with a -1 fallback. All eight fare
--    components plus the residual. Silver's dq_flags array flattened to typed
--    booleans so DAX never parses an array.
--
--    dim_zone is joined AS-OF the pickup date, not on the current version.
--    PORT NOTE: list_contains(array, x) is DuckDB; Spark SQL is
--    array_contains(array, x). In Fabric, partition this table by date_sk.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_trip AS
SELECT
    ROW_NUMBER() OVER (ORDER BY s.pickup_ts, s.trip_id) AS trip_sk,
    s.trip_id,                                       -- degenerate dimension

    COALESCE(d.date_sk,     -1) AS date_sk,
    COALESCE(t.time_sk,     -1) AS time_sk,
    COALESCE(pz.zone_sk,    -1) AS pickup_zone_sk,   -- role-playing 1
    COALESCE(dz.zone_sk,    -1) AS dropoff_zone_sk,  -- role-playing 2
    COALESCE(v.vendor_sk,   -1) AS vendor_sk,
    COALESCE(p.payment_sk,  -1) AS payment_sk,
    COALESCE(r.ratecode_sk, -1) AS ratecode_sk,
    COALESCE(wb.weather_band_sk, -1) AS weather_band_sk,

    s.pickup_ts, s.dropoff_ts,

    s.passenger_count, s.trip_distance, s.trip_duration_min,
    s.fare_amount, s.extra, s.mta_tax, s.tip_amount, s.tolls_amount,
    s.improvement_surcharge, s.congestion_surcharge, s.airport_fee,
    s.total_amount, s.component_sum, s.total_residual,

    s.is_billable, s.is_card_payment, s.is_airport_ratecode, s.store_and_fwd,

    list_contains(s.dq_flags, 'NULL_BLOCK')       AS is_null_block,
    list_contains(s.dq_flags, 'ZERO_DISTANCE')    AS is_zero_distance,
    list_contains(s.dq_flags, 'ZERO_PASSENGERS')  AS is_zero_passengers,
    (list_contains(s.dq_flags, 'NEGATIVE_FARE')
     OR list_contains(s.dq_flags, 'NEGATIVE_TOTAL')) AS is_negative_amount,
    list_contains(s.dq_flags, 'NON_PLACE_ZONE')   AS is_non_place_zone,
    list_contains(s.dq_flags, 'TOTAL_MISMATCH')   AS is_total_mismatch,
    list_contains(s.dq_flags, 'OUT_OF_PERIOD')    AS is_out_of_period,
    len(s.dq_flags)                               AS dq_flag_count

FROM silver_trip s
LEFT JOIN dim_date d
       ON d.date_sk = CAST(strftime(s.partition_date, '%Y%m%d') AS INTEGER)
LEFT JOIN dim_time t
       ON t.time_sk = s.pickup_hour
LEFT JOIN dim_zone pz
       ON pz.location_id = s.pu_location_id
      AND s.partition_date >= pz.valid_from
      AND (s.partition_date < pz.valid_to OR pz.valid_to IS NULL)
LEFT JOIN dim_zone dz
       ON dz.location_id = s.do_location_id
      AND s.partition_date >= dz.valid_from
      AND (s.partition_date < dz.valid_to OR dz.valid_to IS NULL)
LEFT JOIN dim_vendor   v ON v.vendor_id    = s.vendor_id
LEFT JOIN dim_payment  p ON p.payment_type = s.payment_type
LEFT JOIN dim_ratecode r ON r.ratecode_id  = s.ratecode_id
LEFT JOIN weather_hour_band wb
       ON wb.weather_date = s.partition_date AND wb.weather_hour = s.pickup_hour;

-- ----------------------------------------------------------------------------
-- 7. fact_trip_daily_agg — date x pickup zone x ratecode. ~133x compression.
--
--    Derived FROM THE FACT, never re-derived from Silver: two paths to the same
--    number is two chances to disagree. It must reconcile exactly (G11).
--
--    Weather and time are deliberately absent from this grain. Both vary by
--    hour; rolling to a day would require picking a daily summary (mean temp?
--    worst hour?) and that choice would be invisible to whoever reads the number
--    later. A conformed dimension does not have to appear at every grain — it
--    has to mean the same thing at the grains where it does appear.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_trip_daily_agg AS
SELECT
    date_sk, pickup_zone_sk, ratecode_sk,
    COUNT(*)                  AS trip_count,
    SUM(passenger_count)      AS passenger_count,
    SUM(trip_distance)        AS total_distance,
    SUM(trip_duration_min)    AS total_duration_min,
    SUM(fare_amount)          AS fare_amount,
    SUM(tip_amount)           AS tip_amount,
    SUM(tolls_amount)         AS tolls_amount,
    SUM(congestion_surcharge) AS congestion_surcharge,
    SUM(airport_fee)          AS airport_fee,
    SUM(total_amount)         AS total_amount,
    SUM(CASE WHEN is_billable THEN 1 ELSE 0 END)               AS billable_trips,
    SUM(CASE WHEN is_card_payment THEN 1 ELSE 0 END)           AS card_trips,
    SUM(CASE WHEN is_card_payment THEN tip_amount ELSE 0 END)  AS card_tip_amount,
    SUM(CASE WHEN is_card_payment THEN fare_amount ELSE 0 END) AS card_fare_amount,
    SUM(dq_flag_count)        AS dq_flag_count
FROM fact_trip
GROUP BY 1, 2, 3;

-- ============================================================================
-- Invariants. Mirrored as a regression suite in tests/test_gold.py.
--
--   G1  grain preserved: fact rows = silver rows
--   G2  trip_sk is unique
--   G3  trip_id is unique (the business key survived the joins)
--   G4  no surrogate key is NULL
--   G5  every FK resolves to a dimension row
--   G6  exactly one is_current row per location_id
--   G7  SCD2 validity windows never overlap
--   G8  every dimension has an unknown member at -1
--   G9  money conserved through the joins: total_amount
--   G10 money conserved for every fare component
--   G11 aggregate fact reconciles to the detail fact
--   G12 every trip resolved a zone version valid on its own pickup date
--
-- G9 and G10 are the strongest: after eight joins including two SCD2 as-of
-- joins, every money column still totals exactly what Silver had. If any join
-- fans out or drops rows, the total moves and the build stops.
--
-- MEASURE ADDITIVITY — the table that stops a report being wrong:
--   fare_amount .. total_amount  fully additive; total_amount is authoritative
--   component_sum                additive but != total_amount (ADR-006)
--   total_residual               the reconciliation gap, as a measurable quantity
--   passenger_count              additive; NULL where the driver did not enter one
--   trip_distance                additive, but NEVER average it (ADR-006)
--   trip_duration_min            NON-additive; average or median only
--   is_* booleans                count, not sum
-- ============================================================================
