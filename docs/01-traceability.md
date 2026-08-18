# Charter Traceability

Every charter commitment maps to a phase, an artefact, and evidence.
No row gets deleted. Scope changes get an ADR reference, not silence.

**Last updated:** 2026-08-15 (end of Phase 3, after the Phase 2–3 rebuild)

## Status legend

| Status | Meaning |
|---|---|
| Not started | No work done |
| In progress | Partially delivered, or delivered in prototype form only |
| Deferred | Consciously moved to a later phase, with an ADR explaining why |
| Complete | Delivered and evidenced in the repo |

---

## Matrix

| # | Charter commitment | Phase | Artefact | Status | Evidence / ADR |
|---|---|---|---|---|---|
| 1 | KPI: revenue per vehicle hour | 4 → 6b | DAX measure | **Not derivable from batch** | There is no vehicle or medallion in TLC data. Substitutes delivered: `Revenue per Trip` ($26.86), `Revenue per Mile` ($8.33). The true KPI needs the telemetry stream — `docs/phase-04-log.md` |
| 2 | KPI: idle time % | 4 → 6b | DAX measure | **Not derivable from batch** | No ping between trips. `Net Zone Flow` is a documented weak proxy — **ADR-011** |
| 3 | KPI: cancellation rate by zone | 6b | KQL + DAX measure | **Not in the data** | A cancelled trip never engages a meter. Stream-only |
| 4 | KPI: forecast MAPE beats seasonal-naive | 7 | `ai/forecast.ipynb` | Not started | |
| 5 | Finance: P&L by zone and month, daily refresh | 5 | Exec report | **Rescoped to Revenue Intelligence** | The data has revenue and no costs. Renamed rather than faked; an optional labelled what-if cost model is specified in `docs/dax-catalog.md` |
| 6 | Ops: where are vehicles idle right now | 6b | Real-time dashboard | Not started | |
| 7 | Exec: plain-English questions | 7 | NL-to-query agent | Not started | |
| 8 | TLC trip records ingested | 1 → 6a | Bronze + Silver | **In progress** | Profiled and built locally, `notebooks/02_silver_build.ipynb` — all 20 profiling questions answered with output, 12 invariants passing, 9.55M rows conserved. Metadata-driven pipeline, control table, ForEach and watermark deferred to 6a — **ADR-002** |
| 9 | Zone lookup ingested | 2 → 3 | `dim_zone` (SCD2) | **Complete** | `silver_zone` (265 rows, `is_real_place`) → `dim_zone` SCD2 with a proven change, 267 rows. 0 orphans. G6, G7, G12 passing — **ADR-005** |
| 10 | Weather ingested | 3 | `silver_weather_hourly` | **Complete** | `notebooks/04_weather_build.ipynb` — 2,183 hours, Open-Meteo, UTC-fetched and IANA-converted, DST-conformed to trip timestamps, 7 invariants passing — **ADR-008** |
| 11 | Simulated event stream | 6b | `streaming/producer.py` | Not started | |
| 12 | End-to-end refresh under 15 min | 8 | Measured and documented | Not started | Any local timing is provisional — **ADR-002** |
| 13 | All artefacts version-controlled | 0-9 | This repo | **In progress** | Public repo: 12 documents, 9 ADRs, 3 executed notebooks, 3 SQL files, 79 tests in 5 files |
| 14 | Deployable via pipeline | 8 | Deployment pipeline Dev→Test→Prod | Not started | Requires capacity — **ADR-002** |
| 15 | Public data only, no client or employer data | 0-9 | Ongoing discipline | **Holding** | Independent tenant built specifically to guarantee this — **ADR-001** |
| 16 | Total budget under $60 | 0-9 | Cost tracking | **On track** | $0 spent to end of Phase 2 — **ADR-002** |

---

## Additional commitments adopted after the charter

These were not in the original charter but became commitments during
Phases 1-2 and are tracked here so they cannot quietly disappear.

| # | Commitment | Phase | Status | Evidence / ADR |
|---|---|---|---|---|
| 17 | Nothing silently dropped: every row flagged or quarantined | 2 | **Complete** | `notebooks/02_silver_build.ipynb`, 12 invariants passing — **ADR-003** |
| 18 | Per-month flag counts emitted to `dq_results` every run | 2 | **Complete** | `notebooks/02_silver_build.ipynb`, `dq_results` table |
| 19 | Partition by pickup date, never by filename | 2 | **Complete** | invariant S6 passing |
| 20 | Distance measures use median, not mean | 4 | **Complete** | `Median Trip Distance` (1.74 mi) is the published measure; `Avg Trip Distance` (3.22 mi) is retained hidden as a documented trap — `docs/dax-catalog.md`, **ADR-006** |
| 21 | Bronze tolerates additive schema drift (`cbd_congestion_fee`, 2025+) | 2 | **Complete, proven on real data** | `union_by_name = true`; 12 tests — 6 synthetic, 6 against the real `yellow_tripdata_2025-01.parquet`. Naive read discards **$1,679,956.50** in one month — **ADR-009** |
| 22 | Phase 6 split into 6a / 6b / 6c to fit the 60-day window | 6 | Accepted | **ADR-002 amendment** |
| 23 | Collapse exact duplicates, retain refund pairs | 2 | **Complete** | 101,629 refund pairs retained, 1 duplicate collapsed — **ADR-004** |
| 24 | Money stored as DECIMAL, not DOUBLE | 2 | **Complete** | `docs/silver-spec.md` type contract |

## Commitments adopted during the Phase 2–3 rebuild (2026-08-15)

| # | Commitment | Phase | Status | Evidence / ADR |
|---|---|---|---|---|
| 25 | Full fare waterfall carried to Silver and Gold | 2-3 | **Complete** | 8 components + `component_sum` + `total_residual`; G10 conserves every one |
| 26 | `total_amount` authoritative; components not additive to it | 2-3 | **Complete** | 27.84% do not reconcile — **ADR-006** |
| 27 | Hour of day is a first-class grain (`dim_time`) | 3 | **Complete** | 25 rows; demand surface expressible — **ADR-007** |
| 28 | Rate code is a dimension (`dim_ratecode`) | 3 | **Complete** | Airport = 3.5% of trips, 11.7% of revenue — **ADR-007** |
| 29 | Business rules live in dimension attributes, not measures | 3 → 4 | **Complete in Gold** | `is_tip_measurable`, `is_airport`, `is_real_place`, `is_peak`, `is_adverse` — **ADR-007** |
| 30 | Aggregate fact reconciles to the detail fact every run | 3 | **Complete** | `fact_trip_daily_agg`, 133× compression, invariant G11 |
| 31 | All timestamps local NYC wall-clock; weather UTC-fetched and IANA-converted | 2-3 | **Complete** | DST conformance verified both directions — **ADR-008** |
| 32 | Every layer has a regression suite runnable without notebooks | 2-3 | **Complete** | 79 pytest tests, ~3 s — `docs/testing.md` |
| 33 | A spec that no longer matches its build is rewritten, not amended | 0-9 | **Ongoing discipline** | `silver-spec`, `gold-spec` rewritten; `docs/lessons.md` |
| 34 | Every DAX measure has a verified target computed in SQL | 4 | **Complete** | 39 targets in `docs/measure-targets.md`; doubles as the Fabric-port acceptance test — **ADR-010** |
| 35 | Semantic model built locally in Import before the trial starts | 4 | **Complete** | Assembled 2026-08-16. 46 measures, 11 relationships, calc group, 2 field parameters, RLS. 5 targets verified to the cent; RLS verified both directions; 128.83 MiB, baseline in `docs/perf/` — **ADR-010** |
| 38 | RLS proven with the *restricted* persona, not just the permissive one | 4 | **Complete** | Brooklyn manager = 1 row (97,110 trips); director = 8 rows. First attempt was a false pass — role checkbox unticked — `docs/phase-04-log.md` |
| 39 | Performance and size baseline captured before any tuning | 4 | **Complete** | `docs/perf/baseline-import.json` + README. `MEDIAN` = 77% of page DAX time. Model measured twice: 128.83 → **125.94 MiB** after disabling auto date/time (−3 tables, −21 columns) |
| 40 | Semantic model committed as text, not binary | 4 | **Complete** | PBIP/TMDL in Git; `.pbix` and the 85 MB `.pbi/cache.abf` gitignored — **ADR-010** |
| 41 | Every visual answers a stated decision, not "here is a chart" | 5 | **Specified** | `docs/report-design-rationale.md` — four reports, each visual mapped to the decision it supports |
| 42 | Zone map assets built and verified | 5 | **Complete** | `scripts/build_zone_map.py` → 263-zone TopoJSON (0.13 MB) + centroid fallback; 10 tests in `tests/test_zone_map.py` |
| 43 | Two charter reports rescoped rather than faked | 5 | **Complete** | Exec P&L → Revenue Intelligence (no costs in data); Driver performance → Demand & Segments (no driver in data) — `docs/report-design-rationale.md` |
| 37 | Deferred Fabric work is registered rather than assumed | 1-9 | **Ongoing** | Deferred items register below; **ADR-002** carries the rationale and the 6a–8 schedule |
| 36 | Trap measures documented next to their correct version | 4 | **Complete** | Unscoped tip rate (17.61% vs 22.40%), mean distance (3.22 vs 1.74 mi) |

---

## Deferred items register

Anything moved out of its planned phase appears here until it is delivered.

| Item | Planned | Now | Reason | ADR |
|---|---|---|---|---|
| Metadata-driven Data Factory pipeline | 1 | 6a | Requires Fabric capacity; trial clock reserved | ADR-002 |
| Control table + ForEach ingestion loop | 1 | 6a | Same | ADR-002 |
| Watermark-based incremental load | 1 | 6a | Same | ADR-002 |
| Dataflow Gen2 for weather and zones | 1 | 6a | Same. The weather *logic* is built and tested locally; only the orchestration is deferred | ADR-002 |
| ~~dim_zone SCD2 build~~ | 2 | 3 | **Delivered** in Phase 3 | ADR-005 |
| Azure budget alert | 0 | Any | Scope picker would not resolve the subscription; spending limit is on by default, so risk is low | — |
| Bronze profiling notebook (`01_profile_bronze.ipynb`) | 1 | — | **Superseded.** The file was committed empty; its content is now Parts 1–6 of `02_silver_build.ipynb`, where each finding sits next to the rule it justifies | — |
| NYC events / holiday calendar as a source | 1 | 4 | `dim_date.is_us_holiday` covers 11 federal holidays; parades and games are not ingested | — |

## Known gaps at the point of Fabric migration

Recorded so the port starts from an honest baseline. None are blockers.

| Gap | Impact | Where it lands |
|---|---|---|
| Only 3 months of data profiled | The null-block trend past March 2024 is unknown; extrapolation is linear guesswork | 6a, when the window extends |
| `cbd_congestion_fee` never seen in real data | The drift mechanism is tested, the actual column is not | 6a |
| One weather location for 265 zones | Precipitation is the weakest part of the approximation | 7, if the forecast needs it |
| Cause of the −2.50 fare residual unknown | Arithmetic and population established; mechanism is not | open question |
| No cost model | The charter says "P&L by zone"; the data has revenue only | 4 — rename or model costs explicitly |
| Local performance figures are provisional | DuckDB timings say nothing about Spark | 6a — ADR-002 |

## Review cadence

This matrix is updated at the end of every phase. A phase is not closed
until its rows here are accurate.