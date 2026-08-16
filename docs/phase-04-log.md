# Phase 4 Log — Semantic Model

**Date:** 2026-08-15 → 2026-08-16 · **Planned:** Week 5 · **Cost incurred:** $0
**Status: COMPLETE.** Model assembled, verified, measured and committed as PBIP.
One optional optimisation deferred — see "Known follow-ups".

## Objective

Design the semantic model over the Gold star: measures, storage-mode decision,
role-playing dimension, RLS, calculation group and field parameters — locally, in
free tooling, before the Fabric trial clock starts.

## Delivered

| # | Item | Evidence |
|---|---|---|
| 1 | Gold exported to Parquet for Power BI Desktop | `scripts/export_gold.py` → `exports/` (9 files, 553 MB) |
| 2 | 39 measures specified with full DAX | `docs/dax-catalog.md` |
| 3 | **Verified target for every measure** | `docs/measure-targets.md` (generated) |
| 4 | Relationship map, incl. the inactive dropoff join | `docs/dax-catalog.md` |
| 5 | Calculation group — 5 time-intelligence items | `docs/dax-catalog.md` |
| 6 | Two field parameters (metric, dimension) | `docs/dax-catalog.md` |
| 7 | Dynamic RLS by borough via `USERPRINCIPALNAME()` | `docs/dax-catalog.md` |
| 8 | ADR-010 Import now, Direct Lake after the port | `docs/adr/adr-010.md` |
| 9 | ADR-011 Role-playing `dim_zone` | `docs/adr/adr-011.md` |
| 10 | **Tabular Editor build script** — 46 measures, folders, formats, descriptions, calc group, RLS role | `semantic-model/build-model.csx` |
| 11 | RLS seed table, verified against all 8 boroughs in `dim_zone` | `semantic-model/security_borough.csv` |
| 12 | Manual-steps guide for every phase | `docs/manual-steps.md` |

## The idea worth stealing: measures have targets

Every one of the 39 measures has a known-correct total computed in SQL against
the same Gold tables the model reads:

| Measure | Target |
|---|---:|
| Trips | 9,546,890 |
| Total Revenue | $256,441,120.33 |
| Tip Rate % (card only) | 22.40% |
| Airport Revenue % | 11.74% |
| Median Trip Distance | 1.74 mi |

That file gets used twice. **Building locally**, a measure that does not
reproduce its target is wrong and you find out in seconds. **After the Fabric
port**, the same 39 numbers are the acceptance test: same measure, same number,
or the port changed something.

This is the report-layer equivalent of the money-conservation invariant
(G9/G10) — and it is why the model is being built *before* the port rather than
after. Writing DAX against a freshly-migrated warehouse means every wrong number
has two candidate causes; writing it first leaves only one.

## Decisions

| Decision | Rationale | Reference |
|---|---|---|
| Import locally, Direct Lake in 6c | The trial cannot be paused and has zero slack | ADR-010 |
| Parquet export, not DuckDB ODBC | Rehearses the Fabric layout; Gold is Parquet/Delta there anyway | ADR-010 |
| One `dim_zone`, dropoff relationship inactive | Two SCD2 copies is two sets of validity windows to keep aligned | ADR-011 |
| RLS filters **pickup** borough only | A Brooklyn→Manhattan trip belongs to the Brooklyn manager | ADR-011 |
| Reports titled **Revenue Intelligence**, not P&L | The data has no costs. Renaming is honest and free | dax-catalog |
| Two "trap" measures kept, hidden | Documents the error next to the correct version | dax-catalog |

## Two measures kept deliberately wrong

Both hidden, both in the catalogue next to their correct counterpart:

| Trap | Value | Correct version | Value |
|---|---:|---|---:|
| `Tip Rate % (UNSCOPED)` | 17.61% | `Tip Rate % (card only)` | **22.40%** |
| `Avg Trip Distance (DO NOT USE)` | 3.22 mi | `Median Trip Distance` | **1.74 mi** |

Cash tips are not in the data at all, so an unscoped tip rate is a
payment-method metric in disguise. And 122 rows out of 9.55M inflate mean
distance enough to reverse the direction of a finding. **A trap that is
documented stops being rediscovered.**

## Charter KPIs — an honest reckoning

Working through the measure list forced a conclusion that had been deferred since
the charter. Two of the four headline KPIs **cannot be built from this data at
all**:

| Charter KPI | Status |
|---|---|
| Revenue per vehicle hour | **Not derivable.** There is no vehicle and no medallion in the TLC data. `Revenue per Trip` ($26.86) and `Revenue per Mile` ($8.33) are the honest substitutes; the real KPI needs the telemetry stream. |
| Idle time % | **Not derivable.** No ping between trips. `Net Zone Flow` is a weak proxy for where vehicles accumulate. Stream-only (6b). |
| Cancellation rate by zone | **Not in the data.** A cancelled trip never engages a meter. Stream-only (6b). |
| Forecast MAPE vs seasonal-naive | Phase 7, as planned. |

This is not bad news and it should not be buried. It is the strongest available
argument for why the platform has a streaming layer rather than a bolted-on one:
**batch answers what happened and why; the stream answers what is happening now,
because the operational questions are structurally absent from the historical
record.**

## Assembly — measured results

The model was assembled in Power BI Desktop on 2026-08-16 following
`semantic-model/power-query.md` and `docs/manual-steps.md`, and every acceptance
check passed.

### Measure verification — two engines, one answer

| Measure | DuckDB target | Power BI | Match |
|---|---:|---:|---|
| `Trips` | 9,546,890 | 9,546,890 | ✅ |
| `Total Revenue` | $256,441,120.33 | $256,441,120.33 | ✅ |
| `Tip Rate % (card only)` | 22.40% | 22.40% | ✅ |
| `Airport Revenue %` | 11.74% | 11.74% | ✅ |
| `Median Trip Duration (min)` | 12.0 | 12.0 | ✅ |

Borough-level revenue reconciles row by row to the cent, including the total.
**The semantic model and the warehouse agree exactly, computed by two unrelated
engines.** Those same 39 targets become the acceptance test for the Fabric port.

### RLS — verified both directions

| Role test | Result |
|---|---|
| `brooklyn.manager@urbanflow.demo` | 1 row — Brooklyn, 97,110 trips, $3,117,925.16 |
| `nyc.director@urbanflow.demo` | 8 rows — 9,546,890 trips, $256,441,120.33 |

> **A false pass was caught here.** The first attempt ticked *Other user* but not
> the role checkbox, so no RLS was applied at all — and because the director is
> supposed to see everything, the test appeared to pass. Only testing the
> *restricted* persona proves RLS works. The banner must name the role, not just
> the user.

### Performance baseline — `docs/perf/`

| Visual | DAX time |
|---|---:|
| Cards (`Total Revenue`, `Median Trip Duration`) | **1,597 ms** |
| Matrix | 16 ms |
| Table | 14 ms |
| Line | 12 ms |
| Column | 17 ms |

**One measure is ~77% of all DAX time on the page.** `MEDIAN` cannot use
VertiPaq's aggregation shortcuts — it materialises and ranks 9.2M rows, where
`SUM` answers from segment metadata in ~15 ms. A ~100× gap.

This was **predicted in `docs/dax-catalog.md` before the model existed**, then
measured. It is not being "fixed": the mean is wrong on this data (ADR-006), and
a fast wrong number is worse than a slow right one. Three options are recorded in
`docs/perf/README.md`; none applied.

### Model size — VertiPaq Analyzer

**125.94 MiB** for 9,546,890 rows, 46 measures, 13 tables, 111 columns — against
550 MB of Parquet on disk.

Measured twice: **128.83 MiB** as first assembled, **125.94 MiB** after disabling
auto date/time (−2.89 MiB, −3 tables, −21 columns).

The largest column is `component_sum` at 21.4 MiB with **26,512** distinct values.
`trip_id`, dropped at import, has **9,546,890** distinct values as a 32-character
string — a cardinality 360× higher, and VertiPaq's worst case. **Profiling
cardinality before importing, rather than debugging a bloated model afterwards,
is what kept this at 129 MB.**

### One option rejected on purpose

TMDL is a text format, so the `.pbip` could have been hand-authored end to end.
**It was not, and the reasoning is the deliverable here:** a hand-written model
cannot be validated without opening Desktop, and a single syntax error makes
Desktop refuse the entire project — leaving someone to debug hundreds of lines
they did not write.

A Tabular Editor script runs against a model that already opens. Its worst
failure is an error message; the model is never corrupted, and the fallback
(pasting measures from `docs/dax-catalog.md`) still works.

> **Reversible beats fast.** The faster option had an unvalidatable failure mode,
> so it lost. That trade-off is worth stating out loud in an interview.

### Two defects found during assembly

Neither was caught by the 85 pytest tests, because both live downstream of the
warehouse.

**1 · `dim_date` could not be marked as a date table.** The Kimball unknown
member (`date_sk = -1`, `date = NULL`) collides with Power BI's rule that a date
column contains no nulls. Without marking, four measures and the entire
calculation group break. Resolved by keeping the row in the warehouse and
excluding it in Power Query — **ADR-012**. The 18 affected trips land on Power
BI's own blank row and stay counted.

**2 · `fact_trip_daily_agg` was left unconnected.** The assembly guide listed
only the eight `fact_trip` relationships and omitted the aggregate's three. Found
by inspection, not by a test. Fixed to eleven relationships, and the aggregate's
numeric columns hidden so nobody mixes a value from one fact with a measure from
the other.

> The lesson is the same in both cases: **a green test suite validates the
> warehouse, not the consumption layer.** Assembling the model early — rather
> than treating it as a formality after the pipeline is "done" — is what surfaced
> them.

## Known follow-ups

Deliberately deferred, recorded so they are decisions rather than oversights:

| Item | Why deferred |
|---|---|
| ~~Auto date/time on — 3 generated date tables in the TMDL~~ | **Closed 2026-08-16.** Disabled in *Options → Current File → Data Load*; model re-saved. The semantic model is now exactly the 13 tables it declares |
| `component_sum` is 17% of model size and is derived (`total_amount − total_residual`) | 129 MiB is comfortable; correctness before size. First lever when the data window widens |
| `Median` measures cost 1.6 s | The correct answer is worth the wait at this scale (ADR-006) |
| `RepoRoot` in the PBIP is an absolute local path | Power Query has no repo-relative concept. Documented in `semantic-model/power-query.md` — one parameter edit after cloning |

## Carried into Phase 5 (reports)

1. Four reports: Revenue Intelligence (exec), Ops zone map, Segment analysis, Data quality
2. Zone map needs the TLC shapefile converted to TopoJSON — budget half a day
3. Every visual using a mean of distance must be checked against the median
4. Component-breakdown visuals must be labelled composition, not reconciliation
5. Accessibility pass: contrast, tab order, alt text, mobile layout
6. Performance Analyzer before/after table for the tuning writeup

## Assessment

The measures were the easy part. The useful output of this phase was the
verification harness and the KPI reckoning — one gives the Fabric port an
acceptance test it would not otherwise have, and the other resolves a charter
promise that would have failed loudly in Phase 5 review.

Neither is a chart. Both are the kind of thing that survives an interview
question.
