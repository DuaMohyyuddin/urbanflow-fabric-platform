# Silver Layer Specification

**Source of truth:** `notebooks/02_silver_build.ipynb` — every rule below sits
under the cell output that justifies it.
**Portable SQL:** `sql/silver_build.sql` · **Tests:** `tests/test_silver.py`
**Last updated:** 2026-08-15 (Phase 2 rebuild)

## Purpose

Silver is the investigation layer. Every Bronze row survives in some form, fully
typed, with its data-quality history attached. Nothing is deleted.

## Grain

> **One row = one completed metered trip in one vehicle, as reported by one vendor.**

Not one passenger. Not one vehicle-day. Not one booking. `passenger_count = 3` is
one row with a 3 in it — so "passengers carried" is `SUM(passenger_count)` and
"trips" is `COUNTROWS`, and the two will diverge on every visual.

## Tables

| Table | Rows | Purpose |
|---|---:|---|
| `silver_trip` | 9,546,890 | every physically possible row, with `dq_flags` |
| `silver_trip_quarantine` | 7,887 | every impossible row, with the failing rule |
| `silver_zone` | 265 | the zone lookup, plus `is_real_place` |
| `dq_results` | per run | per-month, per-flag counts — run telemetry |

**Conservation:** `silver_trip` + `silver_trip_quarantine` + collapsed duplicates
= source (9,554,778). Asserted every run as invariant S1.

## Identity

TLC data ships no unique key. We derive a deterministic one.

**`trip_id`** = MD5 over nine business columns: `VendorID`,
`tpep_pickup_datetime`, `tpep_dropoff_datetime`, `PULocationID`,
`DOLocationID`, `trip_distance`, `fare_amount`, `total_amount`, `payment_type`.

The money columns are not optional. A key over the non-money columns alone
collapses **101,631 rows**, of which **101,629 are refund pairs** — a +N charge
and its −N reversal sharing every other value. Collapsing them deletes one side
of a real financial event. With the money columns included, exactly **one**
collision remains: two byte-identical rows, a genuine source duplicate, which is
collapsed (ADR-004).

> Correction to the Phase 2 original: that build reported 333 refund pairs. The
> figure came from a different key definition. The current measurement is 101,629.

## The flag catalogue

This is the contract. `tests/test_silver.py` fails if a flag outside this list
appears, or if a listed flag disappears.

### Quarantine rules — the routing key

A row tripping any of these goes to `silver_trip_quarantine` and never to
`silver_trip`. All three are *physically impossible*, not merely unusual: no
cleaning rule can repair them.

| Flag | Rule | Rows | Why |
|---|---|---:|---|
| `IMPOSSIBLE_DURATION` | `dropoff <= pickup` | 2,801 | duration is uncomputable |
| `EXCESSIVE_DURATION` | duration > 12 h | 4,916 | meter left running; p99 is 64 min |
| `IMPOSSIBLE_DISTANCE` | distance > 200 mi | 170 | max observed 312,722 mi |

Total quarantined: 7,887 — **0.083%**. The threshold choice is evidence-led: the
12-hour cut sits far above p99 (63.8 min) and far below the tail (6.6 days).

### Keep-and-flag rules

Recorded on `silver_trip` rows in the `dq_flags` array. A row may carry several;
counts overlap and do not sum.

| Flag | Rule | Rows | Disposition |
|---|---|---:|---|
| `TOTAL_MISMATCH` | `abs(total_residual) > 0.01` | 2,657,728 | keep; see §Money |
| `UNKNOWN_RATECODE` | NULL or not in 1–6 | 847,902 | keep; maps to `dim_ratecode` −1 |
| `NULL_BLOCK` | `passenger_count IS NULL` | 751,397 | keep; monitored trend |
| `UNKNOWN_PAYMENT` | NULL or not in 1–6 | 751,397 | keep; `payment_type = 0` |
| `ZERO_DISTANCE` | `trip_distance = 0` | 213,255 | keep; exclude from distance KPIs |
| `NEGATIVE_FARE` | `fare_amount < 0` | 136,537 | keep; refunds are transactions |
| `NEGATIVE_TOTAL` | `total_amount < 0` | 115,869 | keep; same |
| `ZERO_PASSENGERS` | raw `passenger_count = 0` | 105,700 | keep; mapped to NULL |
| `NON_PLACE_ZONE` | PU or DO in (264, 265) | 93,372 | keep; 264/265 are catch-alls |
| `UNKNOWN_VENDOR` | not in (1, 2) | 566 | keep; vendor 6 is undocumented |
| `OUT_OF_PERIOD` | pickup outside the window | 20 | keep; routed by true date |

**Flags read the raw source column, never the cleaned one.** Computing
`NULL_BLOCK` after the `0 → NULL` passenger mapping inflated it by ~106k rows
until a raw column was preserved. `tests/test_silver.py` asserts the two flags
never co-occur.

## The null block — six markers, one submission path

`passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`
and `Airport_fee` are NULL — and `payment_type` is `0` ("flex fare") — on
**exactly the same 751,962 Bronze rows**. Identical counts to the row. That is
one submission path, not random missingness.

It is **rising**: 4.73% → 6.17% → 11.90% across January, February and March, with
no single-day discontinuity — a phased rollout, not a switchover. Linear
extrapolation puts a 12-month window above 25%.

This is why `dq_results` exists. A rule checked once will not catch it.

## Money — the fare waterfall

All eight components are carried, plus the total:

```
fare_amount + extra + mta_tax + tip_amount + tolls_amount
+ improvement_surcharge + congestion_surcharge + airport_fee  =?  total_amount
```

> An earlier build carried only `fare_amount` and `total_amount`. That made tip
> analysis and total reconciliation impossible and silently discarded the entire
> surcharge structure.

**They do not reliably sum.** 27.84% of rows fail to reconcile, and every
residual is exactly a published surcharge amount:

| Class | Rows | % |
|---|---:|---:|
| reconciles exactly | 6,895,170 | 72.16 |
| parts exceed total by 2.50 (congestion) | 1,836,204 | 19.22 |
| parts fall short by 2.50 (`congestion_surcharge` NULL) | 694,872 | 7.27 |
| parts exceed total by 4.25 (both surcharges) | 72,420 | 0.76 |
| parts exceed total by 1.75 (airport fee) | 53,369 | 0.56 |
| other | 2,743 | 0.03 |

The +2.50 class is the null block. The −2.50 class is ordinary rows.

**`total_amount` is authoritative** (ADR-006). `component_sum` and
`total_residual` are persisted so this is a measurable quantity on a
data-quality report rather than an unexplained variance in a Finance
reconciliation six months from now.

## Type contract

| Column | Bronze | Silver | Reason |
|---|---|---|---|
| `VendorID` | INTEGER | INTEGER | |
| `tpep_*_datetime` | TIMESTAMP | TIMESTAMP | local NYC wall-clock, no offset (ADR-008) |
| `passenger_count` | BIGINT | INTEGER, 0 → NULL | 0 means "not entered", not zero people |
| `trip_distance` | DOUBLE | DECIMAL(10,2) | |
| `RatecodeID` | BIGINT | INTEGER | |
| `store_and_fwd_flag` | VARCHAR | BOOLEAN | Y/N → true/false |
| `PULocationID` / `DOLocationID` | INTEGER | INTEGER | |
| `payment_type` | BIGINT | INTEGER | |
| all money columns | DOUBLE | DECIMAL(10,2) | DOUBLE sums drift; Finance notices |

### Derived columns

| Column | Definition |
|---|---|
| `partition_date` | `CAST(pickup AS DATE)` — never the filename |
| `pickup_hour` | 0–23; hour is a first-class grain (ADR-007) |
| `trip_duration_min` | minutes between pickup and dropoff |
| `component_sum` | the eight fare components, NULLs coalesced to 0 |
| `total_residual` | `total_amount − component_sum` |
| `is_billable` | `total_amount > 0 AND trip_distance > 0` |
| `is_card_payment` | `payment_type = 1` — the only population where tips exist |
| `is_airport_ratecode` | `ratecode_id IN (2, 3)` |
| `dq_flags` | ARRAY&lt;VARCHAR&gt;; never NULL, empty when clean |

## Schema drift

The Bronze read uses `union_by_name = true`. This is **load-bearing**: without
it, DuckDB takes the schema of the first file in the glob and a file that gains a
column has that column **silently dropped** — no error, no warning, no row-count
change, and every invariant here still passes. The TLC adds
`cbd_congestion_fee` from 2025. See ADR-009 and `tests/test_schema_drift.py`.

## Invariants — asserted every run

| # | Invariant |
|---|---|
| S1 | silver + quarantine + collapsed duplicates = source |
| S2 | no `trip_id` appears in both tables |
| S3 | every quarantined row carries at least one quarantine flag |
| S4 | `dq_flags` is never NULL |
| S5 | no clean row breaks a quarantine rule |
| S6 | `partition_date` always derives from pickup |
| S7 | `trip_id` is unique in `silver_trip` |
| S8 | no money column is NULL where Bronze had a value |
| S9 | `component_sum + total_residual = total_amount` |
| S10 | `pickup_hour` is always 0–23 |
| S11 | every location id resolves to `silver_zone` |
| S12 | revenue is conserved from Bronze to Silver + quarantine |

## What changes when this ports to Fabric (Phase 6a)

| Here (DuckDB) | Fabric | Note |
|---|---|---|
| `read_parquet(glob, union_by_name)` | Delta table + `mergeSchema` | same decision, different switch |
| `CREATE OR REPLACE TABLE` | `MERGE INTO` on `trip_id` | full rebuild becomes incremental |
| `list_filter(list, lambda)` | `filter(array, lambda)` | dialect |
| `UNNEST(list) AS t(col)` | `LATERAL VIEW explode(...)` | dialect |
| `QUALIFY` | supported in Spark 3.4+ and Warehouse | no change |
| DuckDB file layout | Delta partitioned by `partition_date` | partition pruning |

The SQL logic transfers essentially unchanged. **The invariants transfer
verbatim, and they are what makes the port safe.**
