# Phase 3 Log — Gold Star Schema

**First built:** 2026-07-29 · **Rebuilt:** 2026-08-15 · **Planned:** Week 4
**Cost incurred:** $0

## Objective

Build a Kimball star schema over Silver: surrogate keys throughout, SCD2 on
`dim_zone`, every rule enforced by an invariant, and a model a business user can
query without knowing anything about the source data's defects.

## Why it was rebuilt

The first build produced a working four-dimension star and eight invariants. It
was not wrong so much as **under-modelled**, and the gap only became visible once
Silver was re-profiled against the full data-understanding checklist:

| Problem | Consequence |
|---|---|
| No `dim_time` | Demand swings 12× between 04:00 and 18:00. The hour × day-of-week surface the ops board and the Phase 7 forecast are both built on was not expressible. |
| No `dim_ratecode` | Airport business — 3.5% of trips, 11.7% of revenue — could not be segmented without hard-coding `IN (2,3)` in every measure. |
| No `dim_weather_band` | The only external demand driver available was absent entirely. |
| No aggregate fact | Exec reporting had to scan 9.5M rows. |
| Fare waterfall missing from Silver | Only `fare_amount` and `total_amount` reached the fact, so revenue composition and tip analysis were impossible. |
| Business rules in measures, not dimensions | `payment_type = 1` would have been copy-pasted into every tip measure. |

Rebuilt rather than extended: see ADR-007.

## Delivered

| # | Item | Evidence |
|---|---|---|
| 1 | Gold build notebook, strategy stated before any code | `notebooks/03_gold_build.ipynb` |
| 2 | Portable SQL for the Fabric port | `sql/gold_build.sql` |
| 3 | `dim_date`, generated, full year + unknown member | 367 rows |
| 4 | `dim_time` — hour, daypart, is_peak | 25 rows |
| 5 | `dim_vendor`, `dim_payment`, `dim_ratecode` | 4 / 8 / 8 rows |
| 6 | `dim_zone` with SCD2 and a proven change | 267 rows |
| 7 | `dim_weather_band`, conformed on (date, hour) | 19 rows |
| 8 | `fact_trip`, grain preserved | 9,546,890 rows |
| 9 | `fact_trip_daily_agg`, reconciling | 71,781 rows, 133× compression |
| 10 | Twelve Gold invariants, all passing | notebook §7 |
| 11 | Usability test — four business questions from the star alone | notebook §8 |
| 12 | ADR-006, ADR-007, ADR-008, ADR-009 | `docs/adr/` |
| 13 | Regression suite | `tests/test_gold.py` |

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
```

Grain: one row per `trip_id`. Eight surrogate keys, all LEFT joined with a −1
fallback. Every dimension has an unknown member.

## Two problems found and fixed during the rebuild

Both were caught by an invariant or a cell output, not by luck.

**1. SCD2 `valid_from` opened at the start of the load window.** Set to
2024-01-01, every trip with a broken vendor clock (the 2002, 2008 and 2009 rows)
fell off the front of every validity window and resolved to `pickup_zone_sk = -1`
— 18 rows losing their zone for no reason. Opening at **1900-01-01** fixed it and
took unresolved zones to zero. An SCD2 initial load must open at
beginning-of-time, not at the start of the data.

**2. Weather demand finding reversed under a control.** The first read showed
rainy hours with the highest trips per hour. Grouping by daypart reversed it:
adverse hours are quieter in *every* daypart. Rain lands disproportionately in
high-demand hours. One extra `GROUP BY` flipped the sign of the conclusion — the
same failure mode as the Phase 1 distance-mean error, in a different costume.

## Twelve invariants (all passing)

| # | Invariant | Result |
|---|---|---|
| G1 | grain preserved: fact rows = silver rows | PASS |
| G2 | `trip_sk` is unique | PASS |
| G3 | `trip_id` is unique (survived the joins) | PASS |
| G4 | no surrogate key is NULL | PASS |
| G5 | every FK resolves to a dimension row | PASS |
| G6 | exactly one `is_current` row per `location_id` | PASS |
| G7 | SCD2 validity windows never overlap | PASS |
| G8 | every dimension has an unknown member at −1 | PASS |
| G9 | money conserved through the joins: `total_amount` | PASS |
| G10 | money conserved for **every** fare component | PASS |
| G11 | aggregate fact reconciles to the detail fact | PASS |
| G12 | every trip resolved a zone version valid on its pickup date | PASS |

G9 and G10 are the strongest: after eight joins including two SCD2 as-of joins,
every money column still totals exactly what Silver had.

## SCD2, demonstrated not just designed

`dim_zone` tracks borough, zone and service_zone via a `row_hash`. A synthetic
change — zone 1 (Newark Airport) `service_zone` EWR → 'Airports (updated)',
effective 2024-06-01 — produced two versions, one current, no gap. The hash
compared 265 incoming zones and flagged exactly one; no false positives.

Because the change lands in June and trips are Jan–Mar, every trip resolves to
the pre-change version — which is exactly what an as-of join should do.

**Stated honestly:** the TLC zone lookup is effectively static. This is a
demonstrated capability, not an operational necessity.

## Design decisions

| Decision | Rationale | Reference |
|---|---|---|
| Unknown member (−1) in every dimension | FKs never NULL, rows never dropped | ADR-005 |
| SCD2 `valid_from` at beginning-of-time | Broken-clock rows keep their zone | ADR-005, this log |
| as-of SCD2 join, not current | The real SCD2 pattern | ADR-005 |
| `total_amount` authoritative over components | 27.8% do not reconcile | ADR-006 |
| `dim_time` and `dim_ratecode` added | The two best segmentations in the data | ADR-007 |
| Business rules as dimension attributes | Set once, not per measure | ADR-007 |
| `dim_weather_band` conformed on (date, hour) | Weather has no trip key | ADR-008 |
| Weather absent from the daily aggregate | Rolling hourly to daily hides a choice | gold-spec |
| Aggregate derived from the fact, never Silver | Two paths = two chances to disagree | gold-spec |

## Carried into Phase 4 (semantic model + DAX)

1. Distance measures use median, never `AVERAGE` (ADR-006)
2. Tip measures filter `dim_payment[is_tip_measurable]` (ADR-007)
3. Revenue-per-mile excludes `is_zero_distance`
4. Role-playing `dim_zone`: `USERELATIONSHIP` vs duplicated dimension — needs an ADR
5. No "revenue by component" visual claiming to sum to `total_amount`
6. RLS by `dim_zone[borough]`
7. Time intelligence on `dim_date`; calculation group for the set

## Assessment

The star schema is unremarkable to build and easy to build wrong. The value was
in G1 and G9/G10 — invariants that would catch a duplicating join or a silent row
drop — and in §8, the usability test: four business questions answered with plain
star joins, no CASE statements, no hard-coded codes. **A model that builds is not
a model that works, and only the second thing is worth shipping.**

The rebuild's real lesson is that the first version's defects were invisible
while the profile was incomplete. The star was a faithful model of a partial
understanding of the data.
