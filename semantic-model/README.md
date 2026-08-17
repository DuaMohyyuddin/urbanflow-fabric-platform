# Semantic model

Power BI Import model over the Gold star. 46 measures, 11 relationships, a
calculation group, two field parameters and dynamic RLS.

Committed as **PBIP/TMDL text**, not `.pbix` — model changes appear as readable
diffs. The binary and its 85 MB data cache are gitignored (ADR-010).

| | |
|---|---|
| Storage mode | Import locally; Direct Lake after the Fabric port (ADR-010) |
| Size | 125.94 MiB · 13 tables · 111 columns |
| Fact | `fact_trip`, 9,546,890 rows |
| Source | `exports/*.parquet` — regenerate with `python scripts/export_gold.py` |

## Contents

| File | Purpose |
|---|---|
| `UrbanFlow.pbip` + `*.SemanticModel/` + `*.Report/` | the model and report, as TMDL |
| `build-model.csx` | Tabular Editor script — creates all measures, the calculation group and the RLS role |
| `check-model.csx` | Tabular Editor script — reports which expected objects are present |
| `security_borough.csv` | RLS mapping, one row per manager per borough |

## Rebuilding from a fresh clone

`exports/` is gitignored, so the model has no data source until it is
regenerated:

```bash
python scripts/export_gold.py
```

Then open `UrbanFlow.pbip` and set the **`RepoRoot`** parameter
(*Transform data → Manage Parameters*) to the clone path. Power Query has no
repo-relative path concept, so `RepoRoot` is stored as an absolute path in
`UrbanFlow.SemanticModel/definition/expressions.tmdl`. Every query derives from
it, so this is a one-parameter change rather than ten query edits.

## Data layer

Ten queries, all authored in the Advanced Editor against the `RepoRoot`
parameter. Two carry deliberate deviations from Gold.

### `fact_trip` — four columns dropped at import

```m
let
    Source  = Parquet.Document ( File.Contents ( RepoRoot & "\exports\fact_trip.parquet" ) ),
    Trimmed = Table.RemoveColumns ( Source, { "trip_sk", "trip_id", "pickup_ts", "dropoff_ts" } )
in
    Trimmed
```

VertiPaq compresses by **cardinality**, not row count; a column whose values are
all distinct cannot be compressed at all. Cardinality was profiled before import:

| Column | Distinct | % of rows | Role |
|---|---:|---:|---|
| `trip_id` | 9,546,890 | 100% | 32-char MD5 — degenerate dimension for warehouse traceability |
| `trip_sk` | 9,546,890 | 100% | surrogate key |
| `pickup_ts` | 4,830,740 | 50.6% | second-level timestamp |
| `dropoff_ts` | 4,826,919 | 50.6% | second-level timestamp |
| *every other column* | ≤ 26,512 | ≤ 0.3% | |

No measure references any of the four. The analysis grain is `date_sk` and
`time_sk` — 93 and 24 distinct values.

The largest column that survived, `component_sum`, has 26,512 distinct values and
costs 21.4 MiB. `trip_id` carries a cardinality **360× higher** as a string,
VertiPaq's worst case; it would have dominated the model.

**The semantic model is a consumption layer and may be narrower than the
warehouse, provided each difference is deliberate and recorded.** Gold keeps
`trip_id` because auditability requires tracing a fact row back to Silver; the
model drops it because no report question needs it. Drill-through to an
individual trip, if it is ever required, is a composite model with a DirectQuery
detail table — not a reason to import 9.5M hashes.

### `dim_date` — unknown member excluded

```m
let
    Source   = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_date.parquet" ) ),
    Calendar = Table.SelectRows ( Source, each [date_sk] <> -1 )
in
    Calendar
```

366 rows in the model against 367 in Gold. *Mark as date table* rejects nulls in
the date column, and the Kimball unknown member has `date = NULL` by design. The
warehouse keeps the row for referential integrity; the 18 broken-clock trips land
on Power BI's own blank row and stay counted. ADR-012.

### The remaining eight

`fact_trip_daily_agg` and the six other dimensions load unmodified.
`security_borough` loads from CSV in this folder and is hidden — the RLS role
expression consults it, so it must have **no relationship** to any table.

## Relationships

Eleven, all many-to-one, single direction. Two facts sharing conformed
dimensions.

| From | To | Active |
|---|---|---|
| `fact_trip[date_sk]` | `dim_date[date_sk]` | ✔ |
| `fact_trip[time_sk]` | `dim_time[time_sk]` | ✔ |
| `fact_trip[pickup_zone_sk]` | `dim_zone[zone_sk]` | ✔ |
| `fact_trip[dropoff_zone_sk]` | `dim_zone[zone_sk]` | ✘ inactive (ADR-011) |
| `fact_trip[vendor_sk]` | `dim_vendor[vendor_sk]` | ✔ |
| `fact_trip[payment_sk]` | `dim_payment[payment_sk]` | ✔ |
| `fact_trip[ratecode_sk]` | `dim_ratecode[ratecode_sk]` | ✔ |
| `fact_trip[weather_band_sk]` | `dim_weather_band[weather_band_sk]` | ✔ |
| `fact_trip_daily_agg[date_sk]` | `dim_date[date_sk]` | ✔ |
| `fact_trip_daily_agg[pickup_zone_sk]` | `dim_zone[zone_sk]` | ✔ |
| `fact_trip_daily_agg[ratecode_sk]` | `dim_ratecode[ratecode_sk]` | ✔ |

`fact_trip_daily_agg` has no measures pointing at it. In Import mode 9.5M rows
answer sub-second, so a 133× smaller table earns nothing; it is connected so the
model is structurally correct, and its numeric columns are hidden so a value from
one fact cannot be mixed with a measure from the other. It becomes load-bearing
under Direct Lake, where scan size drives cost.

Auto date/time is **off** (*Options → Current File → Data Load*). Leaving it on
generated three hidden date tables and 21 columns alongside the modelled
`dim_date` — two date hierarchies in one model is how a report produces two
answers to the same question.

## Verification

Every measure has a known-correct total in `docs/measure-targets.md`, computed in
SQL against the same Gold tables. Five spot checks after assembly:

| Measure | Target | Model |
|---|---:|---:|
| `Trips` | 9,546,890 | ✔ |
| `Total Revenue` | $256,441,120.33 | ✔ |
| `Tip Rate % (card only)` | 22.40% | ✔ |
| `Airport Revenue %` | 11.74% | ✔ |
| `Median Trip Duration (min)` | 12.0 | ✔ |

Borough revenue reconciles row by row to the cent. The same 39 targets become the
acceptance test for the Fabric port.

RLS verified against the **restricted** persona, not only the permissive one:
`brooklyn.manager@urbanflow.demo` resolves to one row (97,110 trips);
`nyc.director@urbanflow.demo` to eight. Testing only the director would have
passed with no role applied at all.

## Related

`docs/dax-catalog.md` · `docs/measure-targets.md` · `docs/perf/` ·
ADR-010, ADR-011, ADR-012
