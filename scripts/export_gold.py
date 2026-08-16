"""Export the Gold star to Parquet for Power BI Desktop, and compute a verified
target value for every DAX measure in docs/dax-catalog.md.

Why this exists
---------------
Power BI Desktop cannot read a DuckDB file. Exporting Gold to Parquet gives the
local semantic model a source, and it rehearses the Fabric layout, where Gold
lives as Parquet/Delta in OneLake anyway.

The second half is the point. Every measure gets an expected value computed in
SQL against the same data the model will read. When a measure is typed into
Power BI it either reproduces that number or it is wrong — and after the Fabric
port, the same targets prove the port did not change anything.

    python scripts/export_gold.py

Writes:  exports/*.parquet
         docs/measure-targets.md
"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "urbanflow.duckdb"
EXPORTS = ROOT / "exports"
TARGETS = ROOT / "docs" / "measure-targets.md"

GOLD_TABLES = [
    "fact_trip", "fact_trip_daily_agg", "dim_date", "dim_time", "dim_zone",
    "dim_vendor", "dim_payment", "dim_ratecode", "dim_weather_band",
]

# Each entry: (display folder, measure name, SQL that returns one scalar, format)
# The SQL is the *definition of correctness* for the DAX in docs/dax-catalog.md.
MEASURES = [
    # ---- Volume ----------------------------------------------------------
    ("Volume", "Trips", "SELECT COUNT(*) FROM fact_trip", "int"),
    ("Volume", "Passengers",
     "SELECT SUM(passenger_count) FROM fact_trip", "int"),
    ("Volume", "Passengers per Trip",
     "SELECT SUM(passenger_count) * 1.0 / COUNT(*) FROM fact_trip", "dec3"),
    ("Volume", "Billable Trips",
     "SELECT COUNT(*) FROM fact_trip WHERE is_billable", "int"),
    ("Volume", "Billable Trip %",
     "SELECT 100.0 * SUM(CASE WHEN is_billable THEN 1 ELSE 0 END) / COUNT(*) FROM fact_trip",
     "pct"),

    # ---- Revenue ---------------------------------------------------------
    ("Revenue", "Total Revenue", "SELECT SUM(total_amount) FROM fact_trip", "money"),
    ("Revenue", "Fare Revenue", "SELECT SUM(fare_amount) FROM fact_trip", "money"),
    ("Revenue", "Tips", "SELECT SUM(tip_amount) FROM fact_trip", "money"),
    ("Revenue", "Tolls", "SELECT SUM(tolls_amount) FROM fact_trip", "money"),
    ("Revenue", "Surcharges",
     """SELECT SUM(extra) + SUM(mta_tax) + SUM(improvement_surcharge)
             + COALESCE(SUM(congestion_surcharge),0) + COALESCE(SUM(airport_fee),0)
        FROM fact_trip""", "money"),
    ("Revenue", "Revenue per Trip",
     "SELECT SUM(total_amount) / COUNT(*) FROM fact_trip", "money"),
    ("Revenue", "Refunds",
     "SELECT SUM(total_amount) FROM fact_trip WHERE total_amount < 0", "money"),
    ("Revenue", "Refund Trips",
     "SELECT COUNT(*) FROM fact_trip WHERE total_amount < 0", "int"),
    ("Revenue", "Gross Revenue",
     "SELECT SUM(total_amount) FROM fact_trip WHERE total_amount > 0", "money"),

    # ---- Tips (scoped) ---------------------------------------------------
    ("Tips", "Card Trips",
     "SELECT COUNT(*) FROM fact_trip WHERE is_card_payment", "int"),
    ("Tips", "Tip Rate % (card only)",
     """SELECT 100.0 * SUM(tip_amount) / NULLIF(SUM(fare_amount), 0)
        FROM fact_trip WHERE is_card_payment AND fare_amount > 0""", "pct"),
    ("Tips", "Tip Rate % (UNSCOPED - do not publish)",
     """SELECT 100.0 * SUM(tip_amount) / NULLIF(SUM(fare_amount), 0)
        FROM fact_trip WHERE fare_amount > 0""", "pct"),
    ("Tips", "Avg Tip per Card Trip",
     "SELECT AVG(tip_amount) FROM fact_trip WHERE is_card_payment", "money"),

    # ---- Distance and duration -------------------------------------------
    ("Distance & Duration", "Total Miles",
     "SELECT SUM(trip_distance) FROM fact_trip", "dec2"),
    ("Distance & Duration", "Median Trip Distance",
     "SELECT median(trip_distance) FROM fact_trip WHERE is_billable", "dec2"),
    ("Distance & Duration", "Avg Trip Distance (DO NOT USE)",
     "SELECT AVG(trip_distance) FROM fact_trip", "dec2"),
    ("Distance & Duration", "Median Trip Duration (min)",
     "SELECT median(trip_duration_min) FROM fact_trip WHERE is_billable", "dec1"),
    ("Distance & Duration", "Revenue per Mile",
     """SELECT SUM(total_amount) / NULLIF(SUM(trip_distance), 0)
        FROM fact_trip WHERE is_billable""", "money"),
    ("Distance & Duration", "Avg Speed (mph)",
     """SELECT SUM(trip_distance) / NULLIF(SUM(trip_duration_min) / 60.0, 0)
        FROM fact_trip WHERE is_billable AND trip_duration_min > 0""", "dec2"),

    # ---- Segments --------------------------------------------------------
    ("Segments", "Airport Trips",
     """SELECT COUNT(*) FROM fact_trip f JOIN dim_ratecode r
          ON r.ratecode_sk = f.ratecode_sk WHERE r.is_airport""", "int"),
    ("Segments", "Airport Revenue",
     """SELECT SUM(f.total_amount) FROM fact_trip f JOIN dim_ratecode r
          ON r.ratecode_sk = f.ratecode_sk WHERE r.is_airport""", "money"),
    ("Segments", "Airport Revenue %",
     """SELECT 100.0 * (SELECT SUM(f.total_amount) FROM fact_trip f
            JOIN dim_ratecode r ON r.ratecode_sk = f.ratecode_sk WHERE r.is_airport)
          / (SELECT SUM(total_amount) FROM fact_trip)""", "pct"),
    ("Segments", "Airport Avg Fare",
     """SELECT AVG(f.total_amount) FROM fact_trip f JOIN dim_ratecode r
          ON r.ratecode_sk = f.ratecode_sk WHERE r.is_airport""", "money"),
    ("Segments", "Peak Hour Trips",
     """SELECT COUNT(*) FROM fact_trip f JOIN dim_time t
          ON t.time_sk = f.time_sk WHERE t.is_peak""", "int"),
    ("Segments", "Weekend Trips",
     """SELECT COUNT(*) FROM fact_trip f JOIN dim_date d
          ON d.date_sk = f.date_sk WHERE d.is_weekend""", "int"),
    ("Segments", "Adverse Weather Trips",
     """SELECT COUNT(*) FROM fact_trip f JOIN dim_weather_band w
          ON w.weather_band_sk = f.weather_band_sk WHERE w.is_adverse""", "int"),

    # ---- Data quality ----------------------------------------------------
    ("Data Quality", "Flagged Trips",
     "SELECT COUNT(*) FROM fact_trip WHERE dq_flag_count > 0", "int"),
    ("Data Quality", "Flagged Trip %",
     "SELECT 100.0 * SUM(CASE WHEN dq_flag_count > 0 THEN 1 ELSE 0 END) / COUNT(*) FROM fact_trip",
     "pct"),
    ("Data Quality", "Null Block %",
     "SELECT 100.0 * SUM(CASE WHEN is_null_block THEN 1 ELSE 0 END) / COUNT(*) FROM fact_trip",
     "pct"),
    ("Data Quality", "Zero Distance %",
     "SELECT 100.0 * SUM(CASE WHEN is_zero_distance THEN 1 ELSE 0 END) / COUNT(*) FROM fact_trip",
     "pct"),
    ("Data Quality", "Reconciliation Gap",
     "SELECT SUM(total_residual) FROM fact_trip", "money"),
    ("Data Quality", "Unreconciled Trip %",
     "SELECT 100.0 * SUM(CASE WHEN is_total_mismatch THEN 1 ELSE 0 END) / COUNT(*) FROM fact_trip",
     "pct"),
    ("Data Quality", "Non-Place Zone Trips",
     "SELECT COUNT(*) FROM fact_trip WHERE is_non_place_zone", "int"),
    ("Data Quality", "Unknown Ratecode Trips",
     "SELECT COUNT(*) FROM fact_trip WHERE ratecode_sk = -1", "int"),
]

FMT = {
    "int":   lambda v: f"{int(v):,}",
    "money": lambda v: f"${float(v):,.2f}",
    "pct":   lambda v: f"{float(v):.2f}%",
    "dec1":  lambda v: f"{float(v):,.1f}",
    "dec2":  lambda v: f"{float(v):,.2f}",
    "dec3":  lambda v: f"{float(v):,.3f}",
}


def main():
    if not DB.exists():
        raise SystemExit(f"{DB} not found — run notebooks 02, 04 and 03 first")

    con = duckdb.connect(str(DB), read_only=True)
    con.sql("SET enable_progress_bar = false")

    EXPORTS.mkdir(exist_ok=True)
    print(f"Exporting Gold to {EXPORTS} ...")
    for table in GOLD_TABLES:
        out = EXPORTS / f"{table}.parquet"
        con.sql(f"COPY {table} TO '{out.as_posix()}' (FORMAT PARQUET)")
        rows = con.sql(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        size = out.stat().st_size / 1024 / 1024
        print(f"  {table:<22} {rows:>10,} rows  {size:>7.1f} MB")

    print(f"\nComputing {len(MEASURES)} measure targets ...")
    lines = [
        "# Measure Targets",
        "",
        "**Generated by `scripts/export_gold.py`. Do not edit by hand.**",
        "",
        "Every measure in `docs/dax-catalog.md` has a known-correct value here,",
        "computed in SQL against the same Gold tables the semantic model reads.",
        "",
        "Use it twice:",
        "",
        "1. **Building the model locally** — a measure that does not reproduce its",
        "   target is wrong, and you find out in seconds instead of in a review.",
        "2. **After the Fabric port** — same measure, same number, or the port",
        "   changed something. This is the report-layer equivalent of the money-",
        "   conservation invariant in `sql/gold_build.sql`.",
        "",
        "Filter context: **no filters** — every value is the whole-model total for",
        "2024 Q1. In Power BI, clear all slicers to compare.",
        "",
        "| Display folder | Measure | Target |",
        "|---|---|---:|",
    ]

    for folder, name, sql, fmt in MEASURES:
        value = con.sql(sql).fetchone()[0]
        rendered = "(blank)" if value is None else FMT[fmt](value)
        lines.append(f"| {folder} | {name} | `{rendered}` |")
        print(f"  {name:<40} {rendered}")

    lines += [
        "",
        "## Measures with no target, and why",
        "",
        "| Measure | Why there is no number |",
        "|---|---|",
        "| Revenue PY, Revenue YoY % | The model holds **one quarter**. There is no prior "
        "year, so these are correctly *blank*. Do not treat a blank as a bug — treat it as "
        "the reason to extend the window before putting time intelligence on a report. |",
        "| Revenue MTD, Rolling 28d Revenue | Depend on filter context; a whole-model total "
        "is meaningless. Verify these against a single named month or date instead. |",
        "| Anything using `USERELATIONSHIP` | Role-playing `dim_zone` measures change meaning "
        "with the active relationship. Verify pickup vs dropoff separately (ADR-011). |",
        "",
        "## Two measures that exist to be argued with",
        "",
        "`Tip Rate % (UNSCOPED - do not publish)` and `Avg Trip Distance (DO NOT USE)` are in",
        "the model deliberately, hidden, as documented traps:",
        "",
        "- The unscoped tip rate reads ~4.8 points lower than the card-only rate because cash",
        "  tips are never recorded. It is a payment-method metric wearing a disguise.",
        "- The average trip distance is inflated ~4x by 122 corrupt rows out of 9.55M, enough",
        "  to reverse the direction of a finding.",
        "",
        "Keeping them visible in the catalogue — next to the correct version — is how the",
        "trap stops being rediscovered. See ADR-006 and `docs/data-quality.md`.",
        "",
    ]

    TARGETS.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nWrote {TARGETS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
