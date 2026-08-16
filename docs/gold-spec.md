# Gold Layer Specification

**Source of truth:** `notebooks/03_gold_build.ipynb`
**Portable SQL:** `sql/gold_build.sql` · **Tests:** `tests/test_gold.py`
**Last updated:** 2026-08-15 (Phase 3 rebuild)

## Purpose

Silver answers *what is in the data*. Gold answers a different question: **what
shape does this data need to be in so a business user can ask a question and get
a correct answer without knowing any of that?**

## The strategy

**1 · Declare the grain first, and never break it.** `fact_trip` is one row per
`trip_id` — the same grain as Silver. If a join changes the row count, the join
is wrong, and an invariant says so.

**2 · Dimensions come from the evidence, not from a template.** Every dimension
exists because the Silver profile proved it was needed.

**3 · Every dimension carries an unknown member at `sk = -1`, and every fact
join is a LEFT join.** Codes outside the TLC dictionary exist in *every*
categorical column. An inner join silently deletes those rows.

**4 · `dim_zone` is role-playing and joined as-of the pickup date.** One physical
dimension, two foreign keys. SCD2 with a row hash; the fact resolves the version
current *when the trip happened*.

**5 · Push flags down to booleans, keep money as it is.** The Silver `dq_flags`
array becomes typed booleans so DAX never parses an array.

**6 · The aggregate fact is a performance object, not a second truth.** It must
reconcile exactly, and an invariant checks that on every run.

**7 · Nothing is done until an invariant proves it.**

## The star

```
             dim_date     dim_time     dim_weather_band
                 |            |               |
                 └────────────┼───────────────┘
                              |
  dim_zone (pickup)  ─────► fact_trip ◄─────  dim_vendor
  dim_zone (dropoff) ─────►    |    ◄─────    dim_payment
                               |
                          dim_ratecode
                               |
                    fact_trip_daily_agg
                (date x pickup zone x ratecode)
```

| Object | Type | Rows | Why it exists | Evidence |
|---|---|---:|---|---|
| `fact_trip` | fact | 9,546,890 | one row per trip | grain |
| `fact_trip_daily_agg` | aggregate | 71,781 | exec reporting, 133× compression | performance |
| `dim_date` | dimension | 367 | gapless calendar; 18 trips dated 2002–2009 | Silver Q4 |
| `dim_time` | dimension | 25 | demand swings 12× between 04:00 and 18:00 | Silver Q7 |
| `dim_zone` | dimension (SCD2) | 267 | the only spatial grain; 264/265 are not places | Silver Q8, Q9 |
| `dim_vendor` | dimension | 4 | vendor 6 is undocumented and broken | Silver Q15, Q19 |
| `dim_payment` | dimension | 8 | tips exist only on card; code 0 exists | Silver Q14, Q16 |
| `dim_ratecode` | dimension | 8 | 3.5% of trips, 11.7% of revenue is airport | Silver Q18 |
| `dim_weather_band` | dimension (conformed) | 19 | the only external demand driver available | notebook 04 |

> `dim_time`, `dim_ratecode` and `dim_weather_band` did not exist in the previous
> star. Without them the three most valuable segmentations in the dataset —
> demand by hour, airport vs street hail, and demand against conditions — cannot
> be expressed as a slicer.

## Business rules live in dimension attributes

Not in measures. Set once, inherited everywhere:

| Attribute | Dimension | Replaces |
|---|---|---|
| `is_tip_measurable` | `dim_payment` | `payment_type = 1` inline in every tip measure |
| `is_revenue_bearing` | `dim_payment` | ad-hoc exclusion of disputes and voids |
| `is_airport` / `service_segment` | `dim_ratecode` | `ratecode_id IN (2,3)` inline |
| `is_real_place` | `dim_zone` | hard-coded `NOT IN (264, 265)` in DAX |
| `is_peak` / `daypart` | `dim_time` | hour-range CASE statements in measures |
| `is_adverse` | `dim_weather_band` | a judgement re-litigated per measure |

## Surrogate keys

Every dimension has an integer surrogate key independent of the business key.
Facts join on surrogate keys only. Unknown member at −1 in every dimension.

**Where the unknown members are actually used:**

| Key | Rows at −1 | Why |
|---|---:|---|
| `ratecode_sk` | 751,397 | the null block; rate code not reported |
| `weather_band_sk` | 20 | pickup hour outside the weather window |
| `date_sk` | 18 | trips dated 2002, 2008, 2009 |
| everything else | 0 | resolves cleanly |

Those 18 date rows are the entire argument for unknown members: an earlier build
inner-joined `dim_date`, dropped exactly them, and the loss was invisible until
an invariant counted rows.

## SCD2 on `dim_zone`

- `row_hash` = MD5 of (borough, zone, service_zone). `location_id` is the natural
  key and is **not** hashed.
- Changed → close the old row (`valid_to`, `is_current = false`) and insert a new
  version with a fresh surrogate key. Unchanged → no-op.
- **`valid_from` opens at 1900-01-01, not at the start of the load window.** Set
  it to the first day of the data and every trip with a broken vendor clock falls
  off the front of the validity window and loses its zone to the unknown member.
  That happened, and cost 18 rows.
- The TLC lookup is effectively static. One synthetic change (zone 1
  `service_zone` → 'Airports (updated)', effective 2024-06-01) is injected to
  prove the mechanism. **This is a demonstrated capability, not an operational
  necessity, and is recorded as such** (ADR-005).

## `dim_weather_band` — conformed on `(date, hour)`

Weather has no trip key and no zone key. Gold carries **conditions**, not
temperatures — nobody slices a report by 37.4 °F. Banding thresholds live in
`silver_weather_hourly` so they are defined once.

The hourly observation is not a dimension member; it is a **bridge view**
(`weather_hour_band`) that resolves a trip's hour to a band. It has no
independent meaning, so it is a view, not a table.

**Weather and time are deliberately absent from `fact_trip_daily_agg`.** Both
vary by hour; rolling to a day means picking a daily summary (mean temperature?
worst hour?) and that choice would be invisible to whoever reads the number
later. A conformed dimension does not have to appear at every grain — it has to
*mean the same thing* at the grains where it appears.

## Measure additivity

| Measure | Additive over | Notes |
|---|---|---|
| `fare_amount` … `total_amount` | all dimensions | `total_amount` is authoritative |
| `component_sum` | all dimensions | additive but ≠ `total_amount` (ADR-006) |
| `total_residual` | all dimensions | the reconciliation gap, measurable |
| `passenger_count` | all dimensions | NULL where not entered; `SUM` ignores it |
| `trip_distance` | all dimensions | **never average it** — use median (ADR-006) |
| `trip_duration_min` | **non-additive** | average or median only |
| `is_*` booleans | count, not sum | quality rate = flagged ÷ rows |

## Invariants

| # | Invariant |
|---|---|
| G1 | grain preserved: fact rows = silver rows |
| G2 | `trip_sk` is unique |
| G3 | `trip_id` is unique (business key survived the joins) |
| G4 | no surrogate key is NULL |
| G5 | every FK resolves to a dimension row |
| G6 | exactly one `is_current` row per `location_id` |
| G7 | SCD2 validity windows never overlap |
| G8 | every dimension has an unknown member at −1 |
| G9 | money conserved through the joins: `total_amount` |
| G10 | money conserved for **every** fare component |
| G11 | aggregate fact reconciles to the detail fact |
| G12 | every trip resolved a zone version valid on its own pickup date |

G9 and G10 are the strongest. After eight joins including two SCD2 as-of joins,
every money column still totals exactly what Silver had — proof that no join
duplicated or dropped a row.

## The usability test

A dimensional model that builds is not a model that works. Section 8 of the
notebook answers four charter questions using **plain star joins only** — fact to
dimension, group by a dimension attribute, no CASE statements, no subqueries
against Silver, no hard-coded codes:

1. Revenue and trips by borough (Exec P&L)
2. Airport vs street hail by revenue share
3. Tip rate by daypart, scoped to card trips
4. Adverse weather vs demand, holding daypart constant

## What changes when this ports to Fabric (Phase 6a)

| Here (DuckDB) | Fabric | Why it matters |
|---|---|---|
| `range(DATE, DATE, INTERVAL)` | `sequence()` + `explode` | dialect only |
| `list_contains(arr, x)` | `array_contains(arr, x)` | dialect only |
| `UPDATE` + `INSERT` for SCD2 | single `MERGE INTO` | atomic; no half-applied state |
| `CREATE OR REPLACE TABLE` | `MERGE` on watermark | full rebuild → incremental |
| no partitioning | partition `fact_trip` by `date_sk` | partition pruning |
| — | `OPTIMIZE` + V-Order | Direct Lake will not perform without it |

## Carried into Phase 4 (semantic model + DAX)

1. Distance measures use median or a trimmed mean, never `AVERAGE`.
2. Tip measures filter `dim_payment[is_tip_measurable]`, never `payment_type = 1`.
3. Revenue-per-mile excludes `is_zero_distance`.
4. Role-playing `dim_zone`: `USERELATIONSHIP` vs a duplicated dimension — ADR.
5. Never build a "revenue by component" visual claiming to sum to `total_amount`.
6. RLS by `dim_zone[borough]` for the region-manager persona.
