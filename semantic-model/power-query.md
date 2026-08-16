# Power Query — loading Gold into Power BI Desktop

Copy-paste M code for all ten queries. Using the Advanced Editor instead of
clicking through *Get Data* is faster, reproducible, and reviewable in Git.

**Created:** 2026-08-16 · Companion to `docs/manual-steps.md` Phase 4

---

## Answering the obvious question first: is this the full data?

**Yes.** `exports/` is not raw taxi data and not a sample — it is the Gold star
schema, and `fact_trip.parquet` holds **all 9,546,890 trips**.

| | Rows |
|---|---:|
| Raw Parquet (3 monthly files) | 9,554,778 |
| `silver_trip` (after quarantine + dedup) | 9,546,890 |
| **`exports/fact_trip.parquet`** | **9,546,890** |

The only "subset" is at source level — three months instead of twelve to
eighteen. That is a scope decision (ADR-002, charter), not a loading shortcut.
100% of what we have goes into the model.

---

## Before you load: drop four columns

VertiPaq compresses by **cardinality**, not row count. A column where every value
is unique cannot be compressed at all. `fact_trip` has four such columns:

| Column | Distinct | % of rows | Why it is here |
|---|---:|---:|---|
| `trip_id` | 9,546,890 | 100% | 32-char MD5 — degenerate dimension for warehouse traceability |
| `trip_sk` | 9,546,890 | 100% | surrogate key — the fact's own identity |
| `pickup_ts` | 4,830,740 | 50.6% | second-level timestamp |
| `dropoff_ts` | 4,826,919 | 50.6% | second-level timestamp |

Every other column in the table has **26,512 distinct values or fewer** — 0.3% of
rows. Those four are in a different league, and together they are likely the
majority of the model's memory.

**None of the 46 measures reference any of them.** The analysis grain is
`date_sk` + `time_sk`, which are 93 and 24 distinct values.

> **This is a genuine modelling point, not a hack.** The semantic model is a
> *consumption* layer and is allowed to be narrower than the warehouse. Gold keeps
> `trip_id` because auditability requires tracing a fact row back to Silver; the
> model drops it because no report question needs it. Two layers, two jobs.
>
> If you later need drill-through to an individual trip, that is a composite
> model with a DirectQuery detail table — not a reason to import 9.5M hashes.

---

## Step 1 — Create the parameter

*Home → Transform data → Manage Parameters → New*

| Field | Value |
|---|---|
| Name | `RepoRoot` |
| Type | Text |
| Current Value | the absolute path to your clone, e.g. `C:\dev\urbanflow-fabric-platform` |

Every query below derives its path from this, so moving the repo means changing
one value instead of ten queries.

> ### ⚠️ If you cloned this repo, change this first
>
> `RepoRoot` is stored in the committed PBIP at
> `UrbanFlow.SemanticModel/definition/expressions.tmdl`, and it holds an
> **absolute path from the machine that built the model**. Power Query has no
> concept of "repo-relative", so this cannot be avoided — only made visible and
> easy to change.
>
> **Two steps after cloning:**
>
> 1. `python scripts/export_gold.py` — `exports/` is gitignored and must be
>    regenerated (see ADR-010).
> 2. Open the PBIP → *Transform data → Manage Parameters* → set `RepoRoot` to
>    your own clone path → *Close & Apply*.
>
> One parameter, one edit. That is the entire portability cost, and it is the
> reason the paths were parameterised instead of hard-coded into ten queries.

---

## Step 2 — Create the queries

For each: *Home → New Source → Blank Query → Advanced Editor* → paste → rename
the query to match the table name exactly (the script and relationships depend on
the names).

### `fact_trip`

```m
let
    Source  = Parquet.Document ( File.Contents ( RepoRoot & "\exports\fact_trip.parquet" ) ),
    // Four unique-per-row columns dropped: warehouse keys and second-level
    // timestamps. No measure references them; together they would dominate the
    // model. See the cardinality table in this file.
    Trimmed = Table.RemoveColumns ( Source, { "trip_sk", "trip_id", "pickup_ts", "dropoff_ts" } )
in
    Trimmed
```

### `fact_trip_daily_agg`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\fact_trip_daily_agg.parquet" ) )
in
    Source
```

### `dim_date` — the one dimension with an extra step

```m
let
    Source   = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_date.parquet" ) ),
    // Remove the unknown member (date_sk = -1, date = null). Power BI's
    // "Mark as date table" rejects a date column containing nulls, and without
    // marking it no time intelligence works. The warehouse keeps the row for FK
    // integrity; the 18 orphan fact rows land on Power BI's own blank row and
    // stay counted. See ADR-012.
    Calendar = Table.SelectRows ( Source, each [date_sk] <> -1 )
in
    Calendar
```

Result: **366 rows** — every day of 2024, no nulls, no gaps. That satisfies all
three of Power BI's date-table rules (date type, no nulls, contiguous).

### The other six dimensions

Identical shape — change the file name each time.

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_time.parquet" ) )
in
    Source
```

Repeat for: `dim_zone`, `dim_vendor`, `dim_payment`, `dim_ratecode`,
`dim_weather_band`. **These keep their unknown members** — only `dim_date` has the
constraint, because only `dim_date` gets marked as a date table.

### `security_borough`

Note the different folder — this one is **committed** to Git, unlike `exports/`.

```m
let
    Source    = Csv.Document (
                    File.Contents ( RepoRoot & "\semantic-model\security_borough.csv" ),
                    [ Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv ] ),
    Headers   = Table.PromoteHeaders ( Source, [ PromoteAllScalars = true ] ),
    Typed     = Table.TransformColumnTypes ( Headers,
                    { { "user_email", type text }, { "borough", type text },
                      { "manager_name", type text } } )
in
    Typed
```

---

## Step 3 — Load and check

*Close & Apply.* Expect a few minutes on first load — 9.5M rows is real work, but
comfortably within what Desktop handles.

Then sanity-check before building anything:

| Check | Expected |
|---|---|
| `fact_trip` row count | 9,546,890 |
| `fact_trip` column count | **34** (38 minus the four dropped) |
| `dim_zone` rows | 267 |
| `dim_date` rows | **366** (367 minus the unknown member — ADR-012) |
| `security_borough` rows | 16 |

---

## Step 4 — Measure the model

Install **DAX Studio** (free) → *Advanced → View Metrics*. This is the
VertiPaq Analyzer, and it tells you exactly which column costs what.

Record the total model size in `docs/perf/` **now**, before any tuning. Two
reasons:

1. It is the baseline for the Phase 6c Import vs Direct Lake comparison (ADR-010).
2. "I profiled column cardinality before importing and dropped four columns that
   contributed nothing to any measure" is a concrete, measurable optimisation —
   the kind with a number attached, which is what §6.2 of the project plan asks
   for.

If you are curious, load `fact_trip` once *without* the `Table.RemoveColumns`
step and compare. The delta is your before/after number.

---

## Common problems

| Symptom | Cause |
|---|---|
| `Parquet.Document` not recognised | Update Power BI Desktop — Parquet support needs a recent build |
| Queries load but relationships fail | Column names must match exactly; check `fact_trip` kept its `*_sk` columns |
| Model is enormous | The `Table.RemoveColumns` step is missing from `fact_trip` |
| RLS returns nothing | `security_borough` must have **no relationship** to `dim_zone` — the role expression consults it, it is not joined |
| Time intelligence returns blank | `dim_date` not marked as a date table (`Table tools → Mark as date table`) |
| `Revenue PY` blank even after marking | **Correct.** One quarter of data, no prior year. Not a bug — see `docs/dax-catalog.md` |
