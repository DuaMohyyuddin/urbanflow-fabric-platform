# Performance baseline — Import model

**Captured:** 2026-08-16 · **Storage mode:** Import · **Source:** `baseline-import.json`
**Model:** 9,546,890 fact rows, 46 measures, 11 relationships

This is the **before** number. It exists so the Phase 6c Import vs Direct Lake
comparison and any DAX tuning have something to be measured against. Captured
before any optimisation, deliberately (ADR-010).

---

## Results

Power BI Performance Analyzer, cold page render, six visuals:

| Visual | Total | DAX query | Render |
|---|---:|---:|---:|
| **Cards** (`Total Revenue`, `Median Trip Duration`) | **2,071 ms** | **1,597 ms** | 93 ms |
| Matrix (daypart × day_name × Trips) | 359 ms | 16 ms | 139 ms |
| Table (service_segment × Airport Revenue %) | 337 ms | 14 ms | 124 ms |
| Line (`Null Block %` by year_month) | 320 ms | 12 ms | 62 ms |
| Column (Trips by borough) | 237 ms | 17 ms | 23 ms |

## The finding

**One measure accounts for ~77% of all DAX time on the page.**

Every visual except the cards resolves its DAX in **12–17 ms**. The card pair
takes **1,597 ms** — roughly **100× longer** — and the reason is the one the
catalogue predicted before the model was ever built:

```dax
Median Trip Duration (min) =
CALCULATE (
    MEDIAN ( fact_trip[trip_duration_min] ),
    KEEPFILTERS ( fact_trip[is_billable] = TRUE )
)
```

`MEDIAN` cannot use VertiPaq's aggregation shortcuts. It has to materialise and
rank the column — 9.2 million billable rows — where `SUM` and `COUNTROWS` are
answered from compressed segment metadata in single-digit milliseconds.

`Median Trip Distance` has the identical shape and the same cost.

> This was **written down as a risk in `docs/dax-catalog.md` before the model
> existed** — *"MEDIAN over 9.5M rows is not cheap. If a visual using it is slow,
> that is the first thing to check in Performance Analyzer."* Predicting it and
> then measuring it is worth more than discovering it by accident.

## Why the measure is not being changed

The mean is **wrong** on this data. 122 corrupt rows out of 9.55M inflate
`AVERAGE(trip_distance)` by ~4× and **reverse the direction** of a finding
(ADR-006). Swapping median for mean would make the page fast and the number
false.

Options, in preference order, for when this actually needs fixing:

1. **Leave it.** 1.6 s on a card nobody stares at is acceptable. Cost of the
   correct answer.
2. **Precompute the median per grain in Gold**, as a column on
   `fact_trip_daily_agg`. Moves the cost to build time. Loses the ability to
   re-median under an arbitrary filter — which is exactly what makes it correct,
   so this is a real trade-off, not a free win.
3. **Approximate.** A decile bucket or a percentile approximation. Fast, and
   defensible if labelled — but it is a different measure and must be named
   differently.

**No change made yet.** Recorded so the decision is deliberate rather than
reactive.

## What to re-measure after the Fabric port

Re-run the identical six-visual page on Direct Lake and compare against this
file. Expect the shape of the answer to change: Direct Lake's cost profile is
driven by column scan and framing, not by VertiPaq residency, so the ranking may
reorder. That difference **is** the Import vs Direct Lake ADR content — measured,
not quoted from documentation.

## How to reproduce

1. Open `semantic-model/UrbanFlow.pbip` in Power BI Desktop
2. Build the six visuals listed above
3. *View → Performance Analyzer → Start recording → Refresh visuals*
4. *Export* → save alongside this file with a name that states the configuration

---

# Model size — VertiPaq Analyzer

**Captured:** 2026-08-16 · DAX Studio 3.5.2 → *Advanced → View Metrics*

| | Before | After |
|---|---:|---:|
| **Total size in memory** | 128.83 MiB | **125.94 MiB** |
| Tables | 16 | **13** |
| Columns | 132 | **111** |
| Fact rows | 9,546,890 | 9,546,890 |

*Before* = as first assembled. *After* = auto date/time disabled (below). Both
measured with DAX Studio → *Advanced → View Metrics*.

**Context:** `fact_trip.parquet` is 550 MB on disk. The whole model — nine tables,
46 measures, a calculation group — is **129 MiB in memory**. Parquet is already
compressed, so that is roughly another 4× from VertiPaq's columnar encoding.

## The nine columns that are ~94% of the model

| Column | Cardinality | Size |
|---|---:|---:|
| `fact_trip[component_sum]` | 26,512 | 21.4 MiB |
| `fact_trip[total_amount]` | 26,267 | 21.4 MiB |
| `fact_trip[trip_distance]` | 5,516 | 17.7 MiB |
| `fact_trip[fare_amount]` | 12,028 | 14.9 MiB |
| `fact_trip[tip_amount]` | 5,427 | 11.1 MiB |
| `fact_trip[trip_duration_min]` | 611 | 10.8 MiB |
| `fact_trip[dropoff_zone_sk]` | 261 | 10.1 MiB |
| `fact_trip[pickup_zone_sk]` | 262 | 9.1 MiB |
| `fact_trip[time_sk]` | 24 | 2.3 MiB |

**This validates the pre-import decision.** The most expensive column in the
model has **26,512** distinct values. `trip_id` — dropped at import — has
**9,546,890**, a cardinality 360× higher, as a 32-character string. A
dictionary-encoded string column with no repeated values is VertiPaq's worst
case; it would have dominated everything above it.

> The four dropped columns (`trip_id`, `trip_sk`, `pickup_ts`, `dropoff_ts`) were
> identified by **profiling cardinality before importing**, not by discovering a
> slow model afterwards. See `semantic-model/power-query.md` for the analysis.

## Two optimisations found, neither applied yet

### 1 · Auto date/time was on — three generated date tables — **fixed**

VertiPaq reported **16 tables** against a model that declares 13. The extras were
`DateTableTemplate_…` and two `LocalDateTable_…`: Power BI generates a hidden date
table for **every date column**, on top of the `dim_date` built deliberately for
the star.

Disabled in *File → Options and settings → Options → **Current File** → Data Load
→ Time intelligence*, and the model re-saved. **Measured result:**

| | Before | After | Change |
|---|---:|---:|---:|
| Size | 128.83 MiB | 125.94 MiB | **−2.89 MiB (−2.2%)** |
| Tables | 16 | 13 | −3 |
| Columns | 132 | 111 | **−21** |

Twenty-one columns for date hierarchies nobody asked for, on top of the eleven
`dim_date` already provides.

> **A small win in bytes, a larger one in correctness.** The field list no longer
> offers a second, accidental date hierarchy beside the modelled one — and two
> date hierarchies in one model is exactly how a report ends up giving two
> different answers to the same question, with no error to explain it.

### 2 · `component_sum` is the single largest column

21.4 MiB — about **17% of the entire model** — and it is **derived**:

```
component_sum = total_amount - total_residual
```

`total_residual` has only **13 distinct values** and is therefore nearly free.
`component_sum` could be dropped from the model and recomputed as a measure with
no loss of meaning, keeping the ADR-006 reconciliation story intact.

**Not done yet**, because 129 MiB is comfortable and correctness work comes
first. Recorded as the next lever if size becomes a constraint — which it will
after the data window widens past three months.

## The number for a CV bullet

Once auto date/time is off and the before/after is measured, this becomes:

> *"Profiled column cardinality before import and removed four unique-per-row
> columns no measure referenced, holding a 9.5M-row semantic model to 129 MB."*

To get the exact **before** figure, reload `fact_trip` once without the
`Table.RemoveColumns` step and re-run VertiPaq Analyzer.
