# Weather Layer Specification

**Source of truth:** `notebooks/04_weather_build.ipynb`
**Portable SQL:** `sql/weather_build.sql` · **Tests:** `tests/test_weather.py`
**Created:** 2026-08-15

## Purpose

Weather is the only external demand driver available to this project, and the
only source with **no trip key and no zone key**. It joins on `(date, hour)` and
nothing else, which makes it the first genuinely conformed dimension in the
build: one observation has to serve `fact_trip` at trip grain, and later the
event stream at per-minute grain.

## Source

| | |
|---|---|
| API | Open-Meteo Historical Archive — free, no key, no rate limit at this volume |
| Location | Central Park, 40.7794 / −73.9692 |
| Period | 2024-01-01 → 2024-03-31, New York local time |
| Grain | one row per hour |
| Rows | **2,183** = 91 days × 24 hours − 1 DST hour |
| Cache | `data/raw/weather_nyc_2024q1_utc.json` — re-runs make no network call |

Variables: `temperature_2m`, `apparent_temperature`, `relative_humidity_2m`,
`precipitation`, `rain`, `snowfall`, `wind_speed_10m`, `weather_code`.
Units: °F, inches, mph — recorded in the notebook output, because a unit assumed
is a unit wrong.

## The timezone rule

**Fetch UTC. Convert locally against the IANA timezone database. Never trust a
`timezone=` parameter until it has passed the DST check.**

Trip timestamps are local NYC wall-clock with no offset. Weather must be on the
same basis or every join is wrong by 4–5 hours — and wrong *invisibly*, because
the numbers still add up, they are just attached to the wrong hour.

The obvious implementation is to ask the API for local time. That was the first
version of this notebook, and it was wrong:

> **Open-Meteo's archive applies one fixed UTC offset to the entire requested
> range** rather than switching at the DST boundary. Request Jan–Mar 2024 for
> New York and every hour is labelled UTC−4 (EDT), even though New York was on
> UTC−5 (EST) until 10 March. It also returns a 24-hour day on 2024-03-10, which
> had 23 hours.

Damage if used unmodified: **1 January – 9 March, about two thirds of the window,
every observation labelled one hour later than it occurred.** The 08:00 rush hour
would be described by 07:00's weather. Nothing errors; no row count changes.

See ADR-008. Verified by
`tests/test_weather.py::test_the_offset_switches_on_the_dst_boundary`.

## The conformance check

The only way to know two series share a time basis is to look at the hour where
local time is provably irregular: **2024-03-10 02:00, which does not exist.**

| | 2024-03-09 | 2024-03-10 | 2024-03-11 |
|---|---:|---:|---:|
| weather hours | 24 | **23** | 24 |
| trips at 02:00 | 4,054 | **0** | — |

Both series skip the hour. They agree on what local time means, and they agree
because the conversion was done against the IANA database rather than trusted to
a query parameter.

`observed_ts_utc` is retained alongside `observed_ts` as an audit trail: it is
the unambiguous source value, and the offset between the two is asserted to be
5 hours in January and 4 hours in late March.

## Banding — the contract

Thresholds are defined **here, once**, and inherited by every downstream measure.

| Band | Definition |
|---|---|
| `temp_band` | Freezing &lt; 32 °F ≤ Cold &lt; 50 ≤ Mild &lt; 70 ≤ Warm &lt; 85 ≤ Hot |
| `precip_band` | Dry = 0 · Light &lt; 0.10 in · Moderate &lt; 0.30 · Heavy ≥ 0.30 |
| `condition` | WMO 4677 collapsed to Clear / Cloudy / Fog / Drizzle / Rain / Snow / Thunderstorm |
| `is_precipitating` | `precipitation_in > 0` |
| `is_snowing` | `snowfall_in > 0` |
| `is_windy` | `wind_mph >= 25` |

Observed condition mix over the quarter: Cloudy 47.2%, Clear 35.0%,
Drizzle 10.1%, Snow 4.2%, Rain 3.6%.

`dim_weather_band` (Gold) is built from the distinct
`temp_band × precip_band × condition` combinations — 18 bands plus an unknown
member. `is_adverse` = Moderate/Heavy precipitation, Snow/Thunderstorm, or
Freezing.

> Note what `is_adverse` captures in a Q1 dataset: it is dominated by
> **Freezing**, not by rain. That is a property of the definition, and it is
> stated here rather than buried.

## Invariants

| # | Invariant |
|---|---|
| W1 | one row per hour, no duplicates |
| W2 | at most one missing hour, and only the DST jump |
| W3 | every hour has a temperature and a condition |
| W4 | no unmapped WMO codes |
| W5 | banding is internally consistent (Dry ⇔ zero precipitation) |
| W6 | weather covers every in-period trip hour |
| W7 | the join cannot fan out — one observation per `(date, hour)` |

W4 matters more than it looks: an unmapped code silently becomes `'Unknown'` and
pollutes the band dimension without failing anything.

## Does weather move demand?

**Uncontrolled, it looks like it does. Controlled, the sign flips.**

| Reading | Result |
|---|---|
| Trips per hour by condition, no control | Rain highest (5,743/h), Snow lowest (3,837/h) |
| Trips per hour by daypart, adverse vs normal | **Adverse lower in every daypart** |

Rain lands disproportionately in the afternoon and evening, when demand is high
anyway. Holding the daypart constant removes the confound and reverses the
apparent effect — and because `is_adverse` in a January–March window is dominated
by freezing, what the controlled table mostly measures is that cold hours are
quiet hours.

**One extra `GROUP BY` flipped the finding.** That is the argument for weather
being a dimension rather than a number on a card.

## Known limitations — recorded, not hidden

- **One location stands in for 265 zones.** Roughly true for temperature; much
  less true for precipitation.
- **Hourly grain cannot resolve a 20-minute squall**, which is exactly the kind
  of event that moves taxi demand.
- **Three months is one winter.** No summer, no hurricane, no heatwave.
- **Weather is a plausible driver and a necessary control variable, not a proven
  one.** The Phase 7 forecast is what tests whether it adds predictive power over
  hour-of-day and day-of-week alone. Do not put "bad weather increases demand" —
  or decreases it — on a slide from this data.

## What changes when this ports to Fabric (Phase 6a)

| Here | Fabric | Note |
|---|---|---|
| `urllib` + local JSON cache | Dataflow Gen2 or Copy activity | the cache becomes a watermark |
| pandas `tz_convert` | Spark `from_utc_timestamp` | **re-verify the DST check after porting** |
| `CREATE OR REPLACE TABLE` | `MERGE INTO` on `observed_ts` | incremental |

The timezone rule is the part that must survive the port. A Spark rewrite that
quietly reintroduces a fixed offset would pass every row-count check in this
repo — which is why `tests/test_weather.py` asserts the offset *changes* at the
boundary rather than asserting it has any particular value.
