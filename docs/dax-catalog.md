# DAX Catalogue

**Phase 4 — semantic model.** 39 measures, organised in display folders.
**Verified targets:** `docs/measure-targets.md` (generated, do not edit)
**Source data:** `exports/*.parquet` — regenerate with `python scripts/export_gold.py`
**Created:** 2026-08-15

---

## How to use this document

Every measure below has a **known-correct total** in `docs/measure-targets.md`,
computed in SQL against the same Gold tables the model reads. Type a measure in,
clear all slicers, and compare. If it does not match, the DAX is wrong — and you
find out in seconds rather than in a review.

The same targets get used a second time after the Fabric port: same measure, same
number, or the port changed something. **This is the report-layer equivalent of
the money-conservation invariant in `sql/gold_build.sql`.**

## Model setup

| | |
|---|---|
| Storage mode | **Import** locally; Direct Lake after the port (ADR-010) |
| Fact | `fact_trip` — 9,546,890 rows, 550 MB as Parquet, ~150–250 MB in VertiPaq |
| Aggregate | `fact_trip_daily_agg` — 71,781 rows, for exec-level visuals |
| Relationships | one active per dimension; `dim_zone` joined twice (ADR-011) |
| Hidden columns | every `*_sk`, `trip_id`, `row_hash` — keys are plumbing, not fields |

**Relationship setup.** Eleven, all single-direction, many-to-one,
fact → dimension. **Two facts at different grains sharing conformed
dimensions** — the standard Kimball multi-fact pattern.

| From | To | Active |
|---|---|---|
| `fact_trip[date_sk]` | `dim_date[date_sk]` | yes |
| `fact_trip[time_sk]` | `dim_time[time_sk]` | yes |
| `fact_trip[pickup_zone_sk]` | `dim_zone[zone_sk]` | **yes** |
| `fact_trip[dropoff_zone_sk]` | `dim_zone[zone_sk]` | **no** — inactive, ADR-011 |
| `fact_trip[vendor_sk]` | `dim_vendor[vendor_sk]` | yes |
| `fact_trip[payment_sk]` | `dim_payment[payment_sk]` | yes |
| `fact_trip[ratecode_sk]` | `dim_ratecode[ratecode_sk]` | yes |
| `fact_trip[weather_band_sk]` | `dim_weather_band[weather_band_sk]` | yes |
| `fact_trip_daily_agg[date_sk]` | `dim_date[date_sk]` | yes |
| `fact_trip_daily_agg[pickup_zone_sk]` | `dim_zone[zone_sk]` | yes |
| `fact_trip_daily_agg[ratecode_sk]` | `dim_ratecode[ratecode_sk]` | yes |

> **`fact_trip_daily_agg` currently has no measures pointing at it, and that is
> deliberate.** In Import mode 9.5M rows already answer sub-second, so a 133×
> smaller table earns nothing. It is connected so the model is structurally
> correct, and its numeric columns are **hidden** so nobody accidentally mixes a
> value from one fact with a measure from the other — the most common modelling
> error in a multi-fact star. It becomes load-bearing in Phase 6c, where Direct
> Lake makes scan size a cost driver.

Mark `dim_date` as a date table on `dim_date[date]`, or no time intelligence
will work.

> **`dim_date` loads 366 rows, not 367.** The unknown member (`date_sk = -1`,
> `date = NULL`) is filtered out in Power Query — Power BI's date table rejects
> nulls. The warehouse keeps the row for FK integrity; the 18 affected trips land
> on Power BI's own blank row and stay counted. **ADR-012.**

---

## Volume

```dax
Trips = COUNTROWS ( fact_trip )

Passengers = SUM ( fact_trip[passenger_count] )

Passengers per Trip = DIVIDE ( [Passengers], [Trips] )

Billable Trips =
CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_billable] = TRUE ) )

Billable Trip % = DIVIDE ( [Billable Trips], [Trips] )
```

> **`Trips` vs `Passengers` will diverge on every visual, and someone will ask
> why.** The answer is the grain: one row is one *trip*, and `passenger_count` is
> a driver-entered number inside it. 9,546,890 trips carried 11,734,602
> passengers — 1.229 per trip.

`Passengers` is deliberately `SUM`, not `SUMX`: ~751k rows have NULL
`passenger_count` (the driver did not enter one) and `SUM` correctly ignores
them rather than treating them as zero.

---

## Revenue

```dax
Total Revenue = SUM ( fact_trip[total_amount] )

Fare Revenue = SUM ( fact_trip[fare_amount] )

Tips = SUM ( fact_trip[tip_amount] )

Tolls = SUM ( fact_trip[tolls_amount] )

Surcharges =
    SUM ( fact_trip[extra] )
  + SUM ( fact_trip[mta_tax] )
  + SUM ( fact_trip[improvement_surcharge] )
  + SUM ( fact_trip[congestion_surcharge] )
  + SUM ( fact_trip[airport_fee] )

Revenue per Trip = DIVIDE ( [Total Revenue], [Trips] )

Refunds =
CALCULATE ( [Total Revenue], KEEPFILTERS ( fact_trip[total_amount] < 0 ) )

Refund Trips =
CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[total_amount] < 0 ) )

Gross Revenue =
CALCULATE ( [Total Revenue], KEEPFILTERS ( fact_trip[total_amount] > 0 ) )
```

> **`Total Revenue` is authoritative — never rebuild it from the components.**
> `[Fare Revenue] + [Tips] + [Tolls] + [Surcharges]` comes to $259.68M against a
> true total of $256.44M. The gap is real, it is 27.8% of rows, and every residual
> is exactly a published surcharge amount (ADR-006).
>
> A component breakdown visual is a **composition** chart, not a reconciliation.
> Label it as such, or a finance stakeholder will catch it in the first review.

`Refunds` returns a negative number by design. 115,869 trips, −$2.99M — these are
disputes, voids and no-charges, and they are the difference between gross
($259.43M) and net ($256.44M) revenue.

---

## Tips

```dax
Card Trips =
CALCULATE ( [Trips], KEEPFILTERS ( dim_payment[is_tip_measurable] = TRUE ) )

Tip Rate % (card only) =
CALCULATE (
    DIVIDE ( [Tips], [Fare Revenue] ),
    KEEPFILTERS ( dim_payment[is_tip_measurable] = TRUE ),
    KEEPFILTERS ( fact_trip[fare_amount] > 0 )
)

Avg Tip per Card Trip =
CALCULATE (
    AVERAGE ( fact_trip[tip_amount] ),
    KEEPFILTERS ( dim_payment[is_tip_measurable] = TRUE )
)
```

**The scope filter uses `dim_payment[is_tip_measurable]`, never
`fact_trip[payment_type] = 1`.** That is the whole point of putting the rule in
the dimension (ADR-007): it is set once, it is visible to anyone reading the
model, and it cannot be mistyped in the fifteenth measure that needs it.

### The trap measure, kept on purpose

```dax
-- HIDDEN. Exists so the trap is documented, not rediscovered.
Tip Rate % (UNSCOPED - do not publish) =
CALCULATE (
    DIVIDE ( [Tips], [Fare Revenue] ),
    KEEPFILTERS ( fact_trip[fare_amount] > 0 )
)
```

| | Value |
|---|---:|
| Tip Rate % (card only) | **22.40%** |
| Tip Rate % (unscoped) | 17.61% |
| Understatement | **4.79 points**, ~21% relative |

Cash tips are not recorded anywhere in this dataset. Cash trips tip 0.03% of the
time, which nobody believes — it is not behaviour, it is an absent column. **An
unscoped tip rate is a payment-method metric wearing a disguise.**

---

## Distance & Duration

```dax
Total Miles = SUM ( fact_trip[trip_distance] )

Median Trip Distance =
CALCULATE (
    MEDIAN ( fact_trip[trip_distance] ),
    KEEPFILTERS ( fact_trip[is_billable] = TRUE )
)

Median Trip Duration (min) =
CALCULATE (
    MEDIAN ( fact_trip[trip_duration_min] ),
    KEEPFILTERS ( fact_trip[is_billable] = TRUE )
)

Revenue per Mile =
CALCULATE (
    DIVIDE ( [Total Revenue], [Total Miles] ),
    KEEPFILTERS ( fact_trip[is_billable] = TRUE )
)

Avg Speed (mph) =
CALCULATE (
    DIVIDE ( [Total Miles], DIVIDE ( SUM ( fact_trip[trip_duration_min] ), 60 ) ),
    KEEPFILTERS ( fact_trip[is_billable] = TRUE ),
    KEEPFILTERS ( fact_trip[trip_duration_min] > 0 )
)
```

### The second trap measure

```dax
-- HIDDEN. 122 rows out of 9,546,890 inflate this ~4x.
Avg Trip Distance (DO NOT USE) = AVERAGE ( fact_trip[trip_distance] )
```

| | Value |
|---|---:|
| Median Trip Distance (billable) | **1.74 mi** |
| Avg Trip Distance | 3.22 mi |

The mean is not merely exaggerated — on the null-block segment it **reverses the
direction** of the finding. `Revenue per Mile` and `Avg Speed` both exclude
`is_zero_distance` rows via `is_billable`, because 213,255 trips recorded zero
miles while still charging a fare, and they destroy any per-mile ratio.

**Performance note:** `MEDIAN` over 9.5M rows is not cheap. If a visual using it
is slow, that is the first thing to check in Performance Analyzer — and swapping
it for a decile approximation is a legitimate documented trade-off, not a
correctness fix.

---

## Segments

```dax
Airport Trips =
CALCULATE ( [Trips], KEEPFILTERS ( dim_ratecode[is_airport] = TRUE ) )

Airport Revenue =
CALCULATE ( [Total Revenue], KEEPFILTERS ( dim_ratecode[is_airport] = TRUE ) )

Airport Revenue % =
DIVIDE ( [Airport Revenue], CALCULATE ( [Total Revenue], REMOVEFILTERS ( dim_ratecode ) ) )

Airport Avg Fare = DIVIDE ( [Airport Revenue], [Airport Trips] )

Peak Hour Trips =
CALCULATE ( [Trips], KEEPFILTERS ( dim_time[is_peak] = TRUE ) )

Weekend Trips =
CALCULATE ( [Trips], KEEPFILTERS ( dim_date[is_weekend] = TRUE ) )

Adverse Weather Trips =
CALCULATE ( [Trips], KEEPFILTERS ( dim_weather_band[is_adverse] = TRUE ) )
```

> **Airport is 3.49% of trips but 11.74% of revenue**, at $90.49 average fare
> against $26.86 overall. `RatecodeID` identifies this *without any geography*,
> which is why `dim_ratecode` exists (ADR-007).

`Airport Revenue %` uses `REMOVEFILTERS ( dim_ratecode )` on the denominator so
the percentage stays against total revenue even when a ratecode slicer is
applied. Without it the measure returns 100% inside its own filter context —
a classic and easily-missed DAX error.

---

## Data Quality

These drive the observability report (Phase 5), which is the report most
portfolio projects do not have.

```dax
Flagged Trips =
CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[dq_flag_count] > 0 ) )

Flagged Trip % = DIVIDE ( [Flagged Trips], [Trips] )

Null Block % =
DIVIDE ( CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_null_block] = TRUE ) ), [Trips] )

Zero Distance % =
DIVIDE ( CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_zero_distance] = TRUE ) ), [Trips] )

Reconciliation Gap = SUM ( fact_trip[total_residual] )

Unreconciled Trip % =
DIVIDE ( CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_total_mismatch] = TRUE ) ), [Trips] )

Non-Place Zone Trips =
CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_non_place_zone] = TRUE ) )

Unknown Ratecode Trips =
CALCULATE ( [Trips], KEEPFILTERS ( dim_ratecode[ratecode_sk] = -1 ) )
```

**`Null Block %` on a line chart by month is the single most useful quality
visual in the model.** It runs 4.73% → 6.17% → 11.90% across the quarter — a
phased rollout, not a switchover, and on track to pass 25% within a year. That is
a trend to monitor, not a number to check once.

---

## Time intelligence

```dax
Revenue MTD = TOTALMTD ( [Total Revenue], dim_date[date] )

Revenue PY = CALCULATE ( [Total Revenue], SAMEPERIODLASTYEAR ( dim_date[date] ) )

Revenue YoY % = DIVIDE ( [Total Revenue] - [Revenue PY], [Revenue PY] )

Revenue Rolling 28d =
CALCULATE (
    [Total Revenue],
    DATESINPERIOD ( dim_date[date], MAX ( dim_date[date] ), -28, DAY )
)
```

> **`Revenue PY` and `Revenue YoY %` are correctly blank.** The model holds one
> quarter; there is no prior year to compare to. That is not a bug — it is the
> reason to extend the data window before putting time intelligence on a report.
>
> Say this in an interview rather than quietly hiding the visual. Shipping a YoY
> card that is permanently blank is worse than not shipping one.

`dim_date` covers all of 2024 even though trips are Jan–Mar, precisely so these
functions have a gapless calendar to walk.

---

## Role-playing `dim_zone`

One physical dimension, two relationships — pickup active, dropoff inactive
(ADR-011).

```dax
Revenue by Dropoff Zone =
CALCULATE (
    [Total Revenue],
    USERELATIONSHIP ( fact_trip[dropoff_zone_sk], dim_zone[zone_sk] )
)

Trips by Dropoff Zone =
CALCULATE (
    [Trips],
    USERELATIONSHIP ( fact_trip[dropoff_zone_sk], dim_zone[zone_sk] )
)

Net Zone Flow = [Trips by Dropoff Zone] - [Trips]
```

`Net Zone Flow` is the operationally interesting one: positive means a zone
absorbs more trips than it originates — vehicles accumulate there and need
repositioning. **That is the closest this batch data gets to the charter's "idle
vehicles" question**, and it is worth saying out loud that it is a proxy, not the
real measure. The real one needs the vehicle telemetry stream (Phase 6b).

---

## Dynamic RLS

Region managers see only their borough.

Add a `security_borough` table (one row per manager per borough) with columns
`user_email` and `borough`, and a **role `Region Manager`** with this filter on
`dim_zone`:

```dax
dim_zone[borough] IN
    SELECTCOLUMNS (
        FILTER ( security_borough, security_borough[user_email] = USERPRINCIPALNAME () ),
        "b", security_borough[borough]
    )
```

Notes that matter in an interview:

- `security_borough` must be **hidden** and have no relationship to `dim_zone` —
  it is consulted by the role expression, not joined.
- Filtering `dim_zone` propagates to `fact_trip` through the *active* (pickup)
  relationship. **A trip from Brooklyn to Manhattan is visible to the Brooklyn
  manager and not the Manhattan one.** That is a real modelling decision, not an
  accident — document it or the first RLS test will look like a bug.
- Test with *View as → Other user*, not by trusting the expression.

---

## Calculation group — Time Intelligence

Built in **Tabular Editor 2** (free). One group, five items, applied to any
measure — instead of writing YTD/PY/YoY variants of all 39.

| Calculation item | Expression |
|---|---|
| Current | `SELECTEDMEASURE ()` |
| MTD | `TOTALMTD ( SELECTEDMEASURE (), dim_date[date] )` |
| QTD | `TOTALQTD ( SELECTEDMEASURE (), dim_date[date] )` |
| PY | `CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( dim_date[date] ) )` |
| YoY % | `DIVIDE ( SELECTEDMEASURE () - CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( dim_date[date] ) ), CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( dim_date[date] ) ) )` |

This is the DP-600 / PL-300 "advanced modelling" evidence: 39 measures × 5 time
variants would be 195 measures written by hand. It is 5 calculation items.

---

## Field parameters

Two, both created via *Modeling → New parameter → Fields*:

**Metric selector** — `Trips`, `Total Revenue`, `Passengers`, `Revenue per Trip`,
`Tip Rate % (card only)`, `Airport Revenue %`. Lets one chart answer six
questions and keeps the report page count honest.

**Dimension selector** — `dim_zone[borough]`, `dim_zone[service_zone]`,
`dim_time[daypart]`, `dim_ratecode[service_segment]`,
`dim_weather_band[band_label]`, `dim_vendor[vendor_name]`.

---

## What-if: cost model (optional, deferred)

The charter says *"P&L by zone"*. **This data has revenue and no costs** — no
fuel, no lease, no commission, no driver pay. The reports are therefore titled
**Revenue Intelligence**, not P&L.

If the P&L framing is wanted later, it needs an explicit and clearly-labelled
assumption layer — two what-if parameters and three measures:

```dax
Estimated Cost = [Total Miles] * 'Cost per Mile'[Cost per Mile Value]
Estimated Margin = [Total Revenue] - [Estimated Cost]
Estimated Margin % = DIVIDE ( [Estimated Margin], [Total Revenue] )
```

Every visual using them must carry the assumption in its title or subtitle.
**Silently calling revenue "P&L" is the kind of thing that ends an interview
badly**; modelling it explicitly and labelling it is the kind of thing that
impresses. Not built yet — it is a scope decision, recorded here so it does not
get made by accident.

---

## Build order

1. Get Data → Folder → `exports/` → load all nine Parquet files.
2. Create the eight relationships above; set the dropoff one **inactive**.
3. Mark `dim_date` as a date table on `dim_date[date]`.
4. Hide every `*_sk`, `trip_id`, `row_hash`.
5. Add measures folder by folder; check each against `docs/measure-targets.md`.
6. Tabular Editor 2 → calculation group.
7. Field parameters, then RLS role and *View as* test.
8. Save as **PBIP** (File → Options → Preview features → *Power BI Project*) so
   TMDL lands in Git as text and model diffs are reviewable in a PR.
