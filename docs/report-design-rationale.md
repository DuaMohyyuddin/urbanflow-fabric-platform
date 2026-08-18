# Report Design Rationale

**Phase 5.** Four reports over the semantic model.
**Created:** 2026-08-18

Every visual here answers a stated decision. A chart that does not change what
someone does is decoration, and decoration is what makes a portfolio report look
like a tutorial exercise.

---

## The four reports, and why these four

The charter names four: Exec P&L, Ops zone map, Driver performance, and a
data-quality report. Two of those cannot be built from this data, and pretending
otherwise would be worse than changing them.

| Charter report | Built | Reason |
|---|---|---|
| Exec P&L | **Revenue Intelligence** | The data has revenue and **no costs** — no fuel, lease, commission or driver pay. Renamed rather than faked. An optional what-if cost layer is specified in `docs/dax-catalog.md` and clearly labelled as assumption |
| Ops zone map | **Ops — Zone Demand** | As planned |
| Driver performance | **Demand & Segments** | **There is no driver and no medallion in TLC data** — both removed for privacy. Replaced with the segmentation the data does support: hour, daypart, rate code, weather |
| Data quality | **Data Quality** | As planned. The report most portfolio projects do not have |

The substitution is not a downgrade. Rate code identifies airport business
without geography, and hour of day drives a 12× swing in demand — both are more
useful to an operator than a driver leaderboard would have been.

---

## Report 1 — Revenue Intelligence

**Audience:** Finance · **Question:** where is revenue, and what moved it?

| Visual | Decision it supports |
|---|---|
| KPI row — `Total Revenue`, `Trips`, `Revenue per Trip`, `Airport Revenue %` | Is the quarter on track, and how much of it is airport business? |
| Revenue by month, column | Which month moved, and by how much |
| Revenue by borough, bar | Where to concentrate supply. Manhattan is 75.6% — the chart's job is to show how lopsided that is |
| `service_segment` breakdown (Street hail / Airport / Negotiated / Out of city) | Airport is 3.5% of trips and 11.7% of revenue at $90.49 average fare. Different business, different pricing lever |
| Refunds table — `Refund Trips`, `Refunds`, by payment type | 115,869 trips, −$2.99M. Finance asks about this population specifically |
| `Gross Revenue` vs `Total Revenue` cards | Makes the refund gap explicit rather than hidden inside a net figure |

**Do not build:** a component-breakdown chart claiming to reconcile to
`Total Revenue`. The eight fare components do not sum to it for 27.8% of rows
(ADR-006). A composition chart is fine; a reconciliation chart is a lie.

---

## Report 2 — Ops: Zone Demand

**Audience:** Operations · **Question:** where is demand, and where do vehicles
accumulate?

| Visual | Decision it supports |
|---|---|
| **Zone choropleth** — `Trips` by `dim_zone[zone]` | Where to position supply, at the finest spatial grain the data has |
| Hour × day-of-week matrix, `Trips` | When to position it. The 12× swing between 04:00 and 18:00 is the whole shift-planning argument |
| `Net Zone Flow` by zone, diverging bar | Positive = the zone absorbs more trips than it originates, so vehicles pile up there |
| Top 10 origin→destination pairs, table | The corridors worth pre-positioning against |
| `daypart` slicer, `borough` slicer | Lets an ops manager ask the question for their own shift and patch |

### The map, honestly

Built from `reports/maps/taxi_zones.topojson` — see "Zone map assets" below.

**`Net Zone Flow` is a proxy, not the real measure.** The charter asks for idle
vehicles in low-demand zones. That is not derivable from trip records: there is
no vehicle id and no ping between trips, so a car that is not earning is
invisible. Flow imbalance is the closest batch data gets. The real measure needs
the telemetry stream (Phase 6b), and the report page says so in a text box rather
than letting a viewer assume otherwise.

**0.38% of trips cannot appear on the map at all** — their pickup zone is 264
(Unknown) or 265 (Outside of NYC), which have no polygon because they are not
places. The page states the excluded share instead of silently dropping it.

---

## Report 3 — Demand & Segments

**Audience:** Operations and pricing · **Question:** which segments behave
differently, and when?

| Visual | Decision it supports |
|---|---|
| `Trips` by `daypart` and `is_weekend` | Shift patterns. Overnight is the only daypart where weekend beats weekday |
| `Tip Rate % (card only)` by `daypart` | PM Peak tips highest at 23.66%. Driver incentive timing |
| Airport vs street hail — trips, revenue, average fare | Two businesses in one dataset |
| Trips per hour by `is_adverse` weather, **split by daypart** | Whether weather moves demand once hour is controlled for |
| `Median Trip Distance` and `Avg Speed (mph)` by daypart | Congestion by time of day |

### One visual that must carry a caption

The weather comparison **must** be shown split by daypart, never as a single
uncontrolled number. Uncontrolled, rainy hours look busiest; holding daypart
constant, adverse hours are quieter in every daypart, because rain concentrates
in hours that were already busy. One `GROUP BY` reverses the finding.

The page carries that sentence. A visual that can be read backwards without a
caption should either get the caption or not ship.

### Two measures that are hidden and stay hidden

`Tip Rate % (UNSCOPED)` and `Avg Trip Distance (DO NOT USE)` exist in the model
as documented traps (ADR-006). They must not appear on any page. They are in the
catalogue so the error is recorded, not so it can be published.

---

## Report 4 — Data Quality

**Audience:** the platform team · **Question:** is the data getting worse?

| Visual | Decision it supports |
|---|---|
| **`Null Block %` by month, line, ascending** | The headline. 4.73% → 6.17% → 11.90% in one quarter. A vendor submission path rolling out, on track past 25% within a year |
| Flag rate bar chart, all eleven `dq_flags` | Which rules fire, and how often |
| `Unreconciled Trip %` and `Reconciliation Gap` cards | The 27.8% / −$3.24M finding from ADR-006, as a monitored number |
| Quality by vendor, matrix | Vendor 6 is broken on every axis. 720 rows, but visible |
| `Non-Place Zone Trips`, `Unknown Ratecode Trips` cards | The populations that fall to unknown members |

### The sort order is load-bearing

The null-block line **must** sort ascending. Sorted the other way it falls from
12% to 4.7% and reads as a problem going away — with correct numbers on every
axis and no error anywhere. That defect shipped once during Phase 4 and was
caught by eye, not by a test.

---

## Cross-cutting

### Theme

`reports/theme/urbanflow-theme.json`, with the reasoning in
`reports/theme/README.md`. A sequential ramp for the choropleth and a diverging
ramp for `Net Zone Flow` — diverging because that measure has a meaningful zero
(a zone that neither gains nor loses vehicles).

Validated by `tests/test_theme.py` before import. Power BI reports a theme
failure with one message covering four possible causes and identifies none of
them, so the checks — required properties, known top-level keys, six-digit hex,
WCAG contrast — run first.

### Accessibility

- Contrast checked against WCAG AA (4.5:1 for text) — the theme's palette is
  chosen for that, not picked for looks
- Alt text on every visual, describing the finding rather than the chart type:
  *"Null-block rate rising from 4.7% to 11.9% across 2024 Q1"*, not
  *"line chart"*
- Tab order set per page so a keyboard user meets the KPI row first
- No information conveyed by colour alone — the diverging flow chart carries
  sign in the label as well as the hue

### Interactions

- Drill-through from any borough to a zone-level detail page
- Bookmarks on the Ops page for **All / AM Peak / PM Peak / Overnight**
- Slicers synced across Reports 1–3, not Report 4 — the quality report is
  deliberately unfiltered, because filtering a defect rate to a subset is how a
  problem gets argued away

### Performance

Baseline is in `docs/perf/`. `Median Trip Duration` costs 1,597 ms against
~15 ms for everything else and accounts for ~77% of page DAX time. It stays: the
mean is wrong on this data (ADR-006), and a fast wrong number is worse than a
slow right one. Any page carrying a median measure gets one, not three.

---

## Zone map assets

Built by `python scripts/build_zone_map.py` into `reports/maps/`:

| File | Purpose |
|---|---|
| `taxi_zones.topojson` | 0.13 MB, 263 zones — Shape Map choropleth |
| `zone_centroids.csv` | lat/lon per zone — bubble-map fallback |

Three things the script handles that are easy to get wrong:

1. **Reprojection.** The TLC ships EPSG:2263 (NY State Plane, survey feet).
   Skipping the conversion to WGS84 produces coordinates in the hundreds of
   thousands and a map that renders nothing.
2. **Size.** Shape Map degrades past roughly 1 MB. Simplification tolerance is a
   parameter and the script reports the resulting size, so fidelity versus render
   speed is a measured choice rather than a default.
3. **The key property.** Shape Map binds on one property and fails **silently**
   if it is missing or the wrong type — a blank grey outline, no error.
   `tests/test_zone_map.py` asserts it is present, integer, and unique.

Two assets rather than one because Shape Map is still a preview visual. A report
should not have a single point of failure in a feature Microsoft has not
committed to.

### An independent confirmation

The shapefile contains **263** zones; `dim_zone` has 265. The two without
geometry are exactly 264 (Unknown) and 265 (Outside of NYC) — the same two
flagged `is_real_place = FALSE` in Silver, inferred at the time from the lookup
CSV alone.

Two unrelated sources, the same conclusion: those rows are not places.
`tests/test_zone_map.py::test_the_non_place_zones_have_no_geometry` pins it.
