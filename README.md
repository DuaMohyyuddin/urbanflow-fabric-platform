# UrbanFlow — Urban Mobility Operations & Revenue Intelligence

End-to-end lakehouse, real-time and AI analytics platform on Microsoft Fabric,
built on NYC TLC yellow taxi trip records.

**Status:** Phases 0–4 complete, built and validated locally. Reports (Phase 5)
next, then Fabric migration. **Cost to date: $0.**

```
Bronze (Parquet, read in place)
   └─ 9,554,778 trips · 2024 Q1 · 3 monthly files + zone lookup + hourly weather
Silver (typed, flagged, conserved)              notebooks/02, 04
   └─ silver_trip 9,546,890 · quarantine 7,887 · silver_zone 265
   └─ silver_weather_hourly 2,183
Gold (Kimball star)                             notebooks/03
   └─ fact_trip 9,546,890 · fact_trip_daily_agg 71,781
   └─ dim_date · dim_time · dim_zone (SCD2) · dim_vendor
      dim_payment · dim_ratecode · dim_weather_band
```

```
Semantic model (Power BI, Import)                notebooks → semantic-model/
   └─ 46 measures · 11 relationships · calc group · dynamic RLS
   └─ 125.94 MiB in memory · committed as PBIP/TMDL text
```

31 invariants across the data layers, plus **85 regression tests** running in
~3 seconds — and 39 measure targets that reconcile the semantic model to the
warehouse **to the cent**.

---

## Why this repo looks the way it does

Most portfolio projects show output. This one is organised to show **judgement**,
because that is what is actually being assessed.

Three things follow from that:

**1 · Every rule sits under the number that justifies it.** The Silver notebook
answers 20 profiling questions with live output, then states the rules those
answers force. Evidence and decision appear together, not in separate documents.

**2 · Nothing is done until an invariant proves it.** Row conservation, money
conservation across eight joins, referential integrity, SCD2 window continuity,
aggregate reconciliation. Two real defects were caught this way and are written
up rather than quietly fixed.

**3 · Corrections stay visible.** Where an earlier number or conclusion was
wrong, `docs/data-quality.md` shows the old value struck through next to the new
one. The failure mode is more instructive than the fact.

---

## Findings

| Finding | Number | Why it matters |
|---|---|---|
| `total_amount` ≠ sum of its components | **27.8%** of rows | Every residual is exactly a published surcharge. The fare components are **not additive** to the total ([ADR-006](docs/adr/adr-006.md)) |
| Tip rate over all trips vs card only | 17.60% vs **22.39%** | Cash tips are absent from the data. An "average tip %" is a payment-method metric in disguise |
| A key without the signed amount | collapses **101,629** refund pairs | A business key must include what makes two rows genuinely different ([ADR-004](docs/adr/adr-004.md)) |
| The "null block" | **751,962** rows, six markers | One submission path, rising 4.7% → 11.9% in a quarter. Monitored, not checked once |
| store-and-forward vs bad timestamps | **≈125×** the normal rate | It predicts quality problems; it is not one |
| Mean trip distance | **122 rows** reverse the finding | 0.001% of the file inflates the mean 4.1×. Never `AVERAGE(trip_distance)` |
| Open-Meteo "local time" | a **fixed** UTC offset | Would have shifted two thirds of the weather window by an hour, invisibly ([ADR-008](docs/adr/adr-008.md)) |
| Naive multi-file Parquet read | **silently drops** a new column | The TLC adds `cbd_congestion_fee` in 2025 ([ADR-009](docs/adr/adr-009.md)) |

---

## Repository map

| Path | What's in it |
|---|---|
| `notebooks/02_silver_build.ipynb` | Profiling → decisions → build → 12 invariants. **Start here.** |
| `notebooks/03_gold_build.ipynb` | Star-schema strategy → build → 12 invariants → usability test |
| `notebooks/04_weather_build.ipynb` | Weather ingestion, the timezone trap, 7 invariants |
| `sql/` | Portable SQL extracted from the notebooks, with `PORT NOTE` markers for Fabric |
| `tests/` | 79 pytest regression tests ([docs/testing.md](docs/testing.md)) |
| `docs/adr/` | 9 architecture decision records |
| `docs/data-quality.md` | Every finding with a row count next to it |
| `docs/silver-spec.md` · `gold-spec.md` · `weather-spec.md` | Layer contracts |
| `docs/01-traceability.md` | Charter commitment → phase → artefact → evidence |
| `docs/report-design-rationale.md` | Which visual answers which decision, and the two charter reports that had to change |
| `docs/lessons.md` | What broke, and what changed as a result |
| `semantic-model/` | The Power BI model as TMDL, its build script, and the column-cardinality analysis |

## Running it

```bash
python -m venv .venv && .venv/Scripts/activate
pip install -r requirements.txt
python scripts/download_tlc.py          # 3 Parquet files, ~150 MB
jupyter lab                             # run notebooks 02 → 04 → 03
pytest                                  # 79 tests
```

Notebook 02 rebuilds `data/urbanflow.duckdb` from scratch; everything derives
from the raw files, so the build is reproducible top to bottom. Notebook 04
caches its API response, so re-runs make no network call.

`data/` is gitignored — the database is ~3.5 GB.

## Architecture decisions

| ADR | Decision |
|---|---|
| [001](docs/adr/adr-001.md) | Independent tenant — public data only |
| [002](docs/adr/adr-002.md) | Defer Fabric to Phase 6; build 1–5 locally |
| [003](docs/adr/adr-003.md) | Quarantine, never delete |
| [004](docs/adr/adr-004.md) | Collapse exact duplicates, retain refund pairs |
| [005](docs/adr/adr-005.md) | Unknown dimension members and as-of SCD2 |
| [006](docs/adr/adr-006.md) | `total_amount` authoritative; components not additive |
| [007](docs/adr/adr-007.md) | Add `dim_time` and `dim_ratecode`; rules live in dimensions |
| [008](docs/adr/adr-008.md) | Local wall-clock timestamps; weather UTC-fetched, IANA-converted |
| [009](docs/adr/adr-009.md) | `union_by_name`; schema drift is tested, not assumed |
| [010](docs/adr/adr-010.md) | Import model locally; Direct Lake after the port |
| [011](docs/adr/adr-011.md) | Role-playing `dim_zone` via `USERELATIONSHIP` |
| [012](docs/adr/adr-012.md) | `dim_date` unknown member: warehouse keeps it, semantic model excludes it |

## What this data does *not* contain

Stated up front, because the charter promises four things and the source
supports two:

| Charter promise | Reality |
|---|---|
| P&L by zone | Revenue only. **No costs exist in this data** — no fuel, lease, commission or driver pay |
| Idle vehicles in low-demand zones | Not derivable. No vehicle ID, no ping between trips |
| Cancellation spikes | Not in the data. A cancelled trip never engages a meter |
| Driver performance | No driver, no medallion — both removed for privacy |

This is the reason the platform has a streaming layer rather than a bolted-on
one: **batch answers what happened and why; the event stream answers what is
happening now, because the operational questions the business cares about are
structurally absent from the historical record.**

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 0–3 | Charter, profiling, Silver, Gold, weather | **Complete, local, $0** |
| 4 | Semantic model: 46 measures, calc group, RLS, field parameters | **Complete** — verified to the cent, 125.94 MiB, PBIP in Git |
| 5 | 4 Power BI reports, accessibility, performance writeup | **In progress** — design rationale, theme and zone map assets built |
| 6a | Fabric migration: Lakehouse, Warehouse, pipelines, Delta | Trial clock starts here |
| 6b | Real-time: producer, Eventstream, Eventhouse, Activator | |
| 6c | Direct Lake semantic model, RLS, performance tuning | |
| 7 | Forecasting, RAG copilot, NL→query agent, eval harness | |
| 8–9 | Governance, CI/CD, runbook, packaging | |

Certification coverage map (PL-300 / DP-600 / DP-700) is in
[docs/01-traceability.md](docs/01-traceability.md).

---

Public data only. Not client work. See [LICENSE](LICENSE).
