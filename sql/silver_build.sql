-- ============================================================================
-- Silver build — NYC TLC yellow taxi
--
-- Dialect: DuckDB. Extracted from notebooks/02_silver_build.ipynb, which is the
-- source of truth: it carries the evidence for every rule below as cell output.
-- Editor SQL linting (MSSQL) flags DuckDB syntax (QUALIFY, list_filter, UNNEST,
-- read_parquet) as errors. These are valid DuckDB.
--
-- Intended to port to Fabric Spark SQL in Phase 6a. Divergence points are marked
-- PORT NOTE inline.
--
-- Outputs:
--   silver_trip             every physically possible row, with dq_flags
--   silver_trip_quarantine  every impossible row, with the failing rule
--   silver_zone             the zone lookup, with is_real_place
--   dq_results              per-month, per-flag run telemetry
--
-- Governing principle: quarantine, never delete. A row is clean, flagged or
-- quarantined, and in every case the reason is recorded and countable.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Bronze — raw Parquet read in place.
--
--    union_by_name = true is load-bearing, not decoration. Without it DuckDB
--    takes the schema of the first file in the glob and reads every other file
--    into that shape, so a file that GAINS a column has that column SILENTLY
--    DROPPED — no error, no warning, no row-count change. The TLC adds
--    cbd_congestion_fee from 2025 onward. See ADR-009 and tests/test_schema_drift.py.
--
--    PORT NOTE: in Fabric this becomes a Delta table reference. Delta schema
--    evolution (mergeSchema) is the equivalent setting and must be enabled
--    deliberately for the same reason.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW bronze AS
SELECT *,
       regexp_extract(filename, 'yellow_tripdata_(\d\d\d\d-\d\d)', 1) AS source_month
FROM read_parquet('data/raw/yellow_tripdata_2024-*.parquet',
                  filename = true, union_by_name = true);

-- ----------------------------------------------------------------------------
-- 2. Typing.
--
--    Money becomes DECIMAL(10,2): DOUBLE sums drift and Finance notices.
--    The raw passenger column is preserved so flags read the SOURCE value, not
--    the cleaned one — computing NULL_BLOCK after the 0 -> NULL mapping once
--    inflated it by ~106k rows.
--
--    trip_id is a deterministic MD5 over nine business columns INCLUDING signed
--    fare_amount, total_amount and payment_type. Excluding the money columns
--    collapses ~101.6k refund pairs (a +N charge and its -N reversal) into single
--    rows, deleting one side of a real financial event. See ADR-004.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW bronze_typed AS
SELECT
    md5(concat_ws('|',
        COALESCE(CAST(VendorID              AS VARCHAR), ''),
        COALESCE(CAST(tpep_pickup_datetime  AS VARCHAR), ''),
        COALESCE(CAST(tpep_dropoff_datetime AS VARCHAR), ''),
        COALESCE(CAST(PULocationID  AS VARCHAR), ''),
        COALESCE(CAST(DOLocationID  AS VARCHAR), ''),
        COALESCE(CAST(trip_distance AS VARCHAR), ''),
        COALESCE(CAST(fare_amount   AS VARCHAR), ''),
        COALESCE(CAST(total_amount  AS VARCHAR), ''),
        COALESCE(CAST(payment_type  AS VARCHAR), '')
    )) AS trip_id,

    CAST(VendorID AS INTEGER)                          AS vendor_id,
    tpep_pickup_datetime                               AS pickup_ts,
    tpep_dropoff_datetime                              AS dropoff_ts,
    -- Partition by pickup date, NEVER by filename: the March file contains April
    -- rows and rows dated 2002, 2008 and 2009.
    CAST(tpep_pickup_datetime AS DATE)                 AS partition_date,
    EXTRACT(hour FROM tpep_pickup_datetime)            AS pickup_hour,

    passenger_count                                    AS passenger_count_raw,
    CASE WHEN passenger_count = 0 THEN NULL
         ELSE CAST(passenger_count AS INTEGER) END     AS passenger_count,

    CAST(trip_distance AS DECIMAL(10,2))               AS trip_distance,
    CAST(RatecodeID AS INTEGER)                        AS ratecode_id,
    CASE WHEN store_and_fwd_flag = 'Y' THEN TRUE
         WHEN store_and_fwd_flag = 'N' THEN FALSE
         ELSE NULL END                                 AS store_and_fwd,

    CAST(PULocationID AS INTEGER)                      AS pu_location_id,
    CAST(DOLocationID AS INTEGER)                      AS do_location_id,
    CAST(payment_type AS INTEGER)                      AS payment_type,

    -- the full fare waterfall: all eight components plus the total.
    -- An earlier build carried only fare_amount and total_amount, which made tip
    -- analysis and total reconciliation impossible.
    CAST(fare_amount           AS DECIMAL(10,2))       AS fare_amount,
    CAST(extra                 AS DECIMAL(10,2))       AS extra,
    CAST(mta_tax               AS DECIMAL(10,2))       AS mta_tax,
    CAST(tip_amount            AS DECIMAL(10,2))       AS tip_amount,
    CAST(tolls_amount          AS DECIMAL(10,2))       AS tolls_amount,
    CAST(improvement_surcharge AS DECIMAL(10,2))       AS improvement_surcharge,
    CAST(congestion_surcharge  AS DECIMAL(10,2))       AS congestion_surcharge,
    CAST(Airport_fee           AS DECIMAL(10,2))       AS airport_fee,
    CAST(total_amount          AS DECIMAL(10,2))       AS total_amount,

    CAST(COALESCE(fare_amount,0) + COALESCE(extra,0) + COALESCE(mta_tax,0)
       + COALESCE(tip_amount,0) + COALESCE(tolls_amount,0)
       + COALESCE(improvement_surcharge,0) + COALESCE(congestion_surcharge,0)
       + COALESCE(Airport_fee,0) AS DECIMAL(10,2))     AS component_sum,

    CAST(total_amount
       - (COALESCE(fare_amount,0) + COALESCE(extra,0) + COALESCE(mta_tax,0)
       + COALESCE(tip_amount,0) + COALESCE(tolls_amount,0)
       + COALESCE(improvement_surcharge,0) + COALESCE(congestion_surcharge,0)
       + COALESCE(Airport_fee,0)) AS DECIMAL(10,2))    AS total_residual,

    -- PORT NOTE: Spark SQL is datediff(unit, start, end) with the same argument
    -- order, but months_between / date_diff semantics differ across engines.
    -- Verify sign and unit after the port.
    date_diff('minute', tpep_pickup_datetime, tpep_dropoff_datetime) AS trip_duration_min
FROM bronze;

-- ----------------------------------------------------------------------------
-- 3. Flagging. Three quarantine rules (the routing key) and eleven keep-flags.
--    All keep-flags read passenger_count_raw, not the cleaned column.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW bronze_flagged AS
SELECT *,
    -- quarantine: physically impossible, cannot be repaired by any rule
    (dropoff_ts <= pickup_ts)  AS q_impossible_duration,
    (trip_duration_min > 720)  AS q_excessive_duration,
    (trip_distance > 200)      AS q_impossible_distance,

    -- keep and flag
    (passenger_count_raw IS NULL)                                AS f_null_block,
    (passenger_count_raw = 0)                                    AS f_zero_passengers,
    (fare_amount  < 0)                                           AS f_negative_fare,
    (total_amount < 0)                                           AS f_negative_total,
    (trip_distance = 0)                                          AS f_zero_distance,
    (vendor_id IS NULL OR vendor_id NOT IN (1,2))                AS f_unknown_vendor,
    (ratecode_id IS NULL OR ratecode_id NOT IN (1,2,3,4,5,6))    AS f_unknown_ratecode,
    (payment_type IS NULL OR payment_type NOT IN (1,2,3,4,5,6))  AS f_unknown_payment,
    (pu_location_id IN (264,265) OR do_location_id IN (264,265)) AS f_non_place_zone,
    (ABS(total_residual) > 0.01)                                 AS f_total_mismatch,
    (partition_date < DATE '2024-01-01'
        OR partition_date >= DATE '2024-04-01')                  AS f_out_of_period
FROM bronze_typed;

-- ----------------------------------------------------------------------------
-- 4. Routing — quarantine.
--    PORT NOTE: list_filter(list, lambda) is DuckDB. Spark SQL is
--    filter(array, lambda); array construction is array(...) not [...].
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE silver_trip_quarantine AS
SELECT
    trip_id, vendor_id, pickup_ts, dropoff_ts, partition_date,
    trip_distance, trip_duration_min, fare_amount, total_amount,
    pu_location_id, do_location_id,
    list_filter([
        CASE WHEN q_impossible_duration THEN 'IMPOSSIBLE_DURATION' END,
        CASE WHEN q_excessive_duration  THEN 'EXCESSIVE_DURATION'  END,
        CASE WHEN q_impossible_distance THEN 'IMPOSSIBLE_DISTANCE' END
    ], x -> x IS NOT NULL) AS quarantine_flags
FROM bronze_flagged
WHERE q_impossible_duration OR q_excessive_duration OR q_impossible_distance;

-- ----------------------------------------------------------------------------
-- 5. Routing — clean.
--    Byte-identical duplicates collapse to one row (ADR-004). Refund pairs do
--    NOT collapse: they differ in the sign of total_amount, which is in the key.
--    PORT NOTE: QUALIFY is supported in Spark 3.4+ and Fabric Warehouse.
--    In Fabric this becomes MERGE INTO on trip_id for incremental load.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE silver_trip AS
SELECT
    trip_id, vendor_id,
    pickup_ts, dropoff_ts, partition_date, pickup_hour, trip_duration_min,
    passenger_count, trip_distance, ratecode_id, store_and_fwd,
    pu_location_id, do_location_id, payment_type,
    fare_amount, extra, mta_tax, tip_amount, tolls_amount,
    improvement_surcharge, congestion_surcharge, airport_fee,
    total_amount, component_sum, total_residual,

    (total_amount > 0 AND trip_distance > 0)  AS is_billable,
    (payment_type = 1)                        AS is_card_payment,
    (ratecode_id IN (2,3))                    AS is_airport_ratecode,

    list_filter([
        CASE WHEN f_null_block       THEN 'NULL_BLOCK'       END,
        CASE WHEN f_zero_passengers  THEN 'ZERO_PASSENGERS'  END,
        CASE WHEN f_negative_fare    THEN 'NEGATIVE_FARE'    END,
        CASE WHEN f_negative_total   THEN 'NEGATIVE_TOTAL'   END,
        CASE WHEN f_zero_distance    THEN 'ZERO_DISTANCE'    END,
        CASE WHEN f_unknown_vendor   THEN 'UNKNOWN_VENDOR'   END,
        CASE WHEN f_unknown_ratecode THEN 'UNKNOWN_RATECODE' END,
        CASE WHEN f_unknown_payment  THEN 'UNKNOWN_PAYMENT'  END,
        CASE WHEN f_non_place_zone   THEN 'NON_PLACE_ZONE'   END,
        CASE WHEN f_total_mismatch   THEN 'TOTAL_MISMATCH'   END,
        CASE WHEN f_out_of_period    THEN 'OUT_OF_PERIOD'    END
    ], x -> x IS NOT NULL) AS dq_flags
FROM bronze_flagged
WHERE NOT (q_impossible_duration OR q_excessive_duration OR q_impossible_distance)
QUALIFY ROW_NUMBER() OVER (PARTITION BY trip_id ORDER BY pickup_ts) = 1;

-- ----------------------------------------------------------------------------
-- 6. silver_zone — the lookup as a conformed dimension source.
--    is_real_place is the attribute the raw CSV does not give you: 264 = Unknown
--    and 265 = Outside of NYC are catch-alls, not locations, and they carry ~1%
--    of all rows. Exposing this as an attribute means reports exclude them by
--    filtering a column rather than hard-coding two magic numbers in DAX.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE silver_zone AS
SELECT
    CAST(LocationID AS INTEGER) AS location_id,
    Borough  AS borough,
    Zone     AS zone,
    service_zone,
    (LocationID NOT IN (264, 265)) AS is_real_place,
    md5(concat_ws('|', COALESCE(Borough,''), COALESCE(Zone,''),
        COALESCE(service_zone,''))) AS row_hash
FROM read_csv_auto('data/raw/taxi_zone_lookup.csv');

-- ----------------------------------------------------------------------------
-- 7. dq_results — run telemetry.
--    One row per (run_date, partition_month, flag). This is what turns the
--    null-block ramp (4.7% -> 11.9% across one quarter) from a one-off
--    observation into a monitored metric.
--    PORT NOTE: UNNEST(list) AS t(col) is DuckDB. Spark SQL is
--    LATERAL VIEW explode(array) t AS col.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE dq_results AS
SELECT current_date AS run_date,
       date_trunc('month', pickup_ts) AS partition_month,
       flag,
       COUNT(*) AS row_count
FROM silver_trip, UNNEST(dq_flags) AS t(flag)
GROUP BY 1, 2, 3;

-- ============================================================================
-- Invariants. These are assertions, not reports. The notebook stops on failure
-- rather than handing a silently broken table to Gold. Mirrored as a regression
-- suite in tests/test_silver.py.
--
--   S1  silver + quarantine + collapsed duplicates = source
--   S2  no trip_id appears in both tables
--   S3  every quarantined row carries at least one quarantine flag
--   S4  dq_flags is never NULL (empty array means clean)
--   S5  no clean row breaks a quarantine rule
--   S6  partition_date always derives from pickup
--   S7  trip_id is unique in silver_trip
--   S8  no money column is NULL where Bronze had a value
--   S9  component_sum + total_residual = total_amount
--   S10 pickup_hour is always 0-23
--   S11 every location id resolves to silver_zone
--   S12 revenue is conserved from Bronze to Silver + quarantine
-- ============================================================================
