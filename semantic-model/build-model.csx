/*
 * UrbanFlow — semantic model build script
 * ---------------------------------------
 * Tabular Editor 2 (free) → Advanced Scripting tab → paste → run (F5).
 *
 * Creates all 46 measures with display folders, format strings and
 * descriptions, plus the Time Intelligence calculation group and the
 * Region Manager RLS role.
 *
 * WHY A SCRIPT AND NOT A HAND-WRITTEN .pbip
 * -----------------------------------------
 * A PBIP/TMDL model authored outside Power BI cannot be validated without
 * opening Desktop. One syntax slip and Desktop refuses the whole project.
 * This script runs against a model you built, so the worst case is that it
 * errors and you paste measures manually — the model is never corrupted.
 * Reversible beats fast. See docs/manual-steps.md.
 *
 * PREREQUISITES (see docs/manual-steps.md, Phase 4)
 *   1. exports/ generated:  python scripts/export_gold.py
 *   2. The nine Parquet files loaded into Power BI Desktop
 *   3. All eight relationships created; dropoff_zone_sk one INACTIVE
 *   4. dim_date marked as a date table on dim_date[date]
 *   5. security_borough.csv loaded and hidden (for the RLS role)
 *
 * VERIFY AFTER RUNNING
 *   Every measure has a known-correct total in docs/measure-targets.md.
 *   Clear all slicers, drop the measure on a card, compare. A mismatch means
 *   the DAX is wrong — not the data.
 */

// ---------------------------------------------------------------------------
// Helper: add a measure, set folder / format / description in one call.
// ---------------------------------------------------------------------------
Action<string, string, string, string, string> M = (name, expr, folder, format, desc) =>
{
    var t = Model.Tables["fact_trip"];
    if (t.Measures.Contains(name)) t.Measures[name].Delete();   // idempotent re-run
    var m = t.AddMeasure(name, expr, folder);
    m.FormatString = format;
    m.Description  = desc;
};

const string CNT   = "#,0";
const string MONEY = "$#,0.00";
const string PCT   = "0.00%";
const string DEC2  = "#,0.00";

// ===========================================================================
// Volume
// ===========================================================================
M("Trips", "COUNTROWS ( fact_trip )", "Volume", CNT,
  "One row = one completed metered trip. Not passengers, not vehicles.");

M("Passengers", "SUM ( fact_trip[passenger_count] )", "Volume", CNT,
  "SUM, not SUMX: ~751k rows have NULL passenger_count (driver did not enter one). "
+ "SUM correctly ignores them rather than treating them as zero.");

M("Passengers per Trip", "DIVIDE ( [Passengers], [Trips] )", "Volume", "#,0.000",
  "Target 1.229. Trips and Passengers diverge on every visual — the answer is the grain.");

M("Billable Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_billable] = TRUE ) )", "Volume", CNT,
  "total_amount > 0 AND trip_distance > 0.");

M("Billable Trip %", "DIVIDE ( [Billable Trips], [Trips] )", "Volume", PCT,
  "Target 96.66%.");

// ===========================================================================
// Revenue
// ===========================================================================
M("Total Revenue", "SUM ( fact_trip[total_amount] )", "Revenue", MONEY,
  "AUTHORITATIVE revenue figure. Never rebuild it from the components — they do "
+ "not sum to it for 27.8% of rows (ADR-006).");

M("Fare Revenue", "SUM ( fact_trip[fare_amount] )", "Revenue", MONEY,
  "The metered time-and-distance charge only.");

M("Tips", "SUM ( fact_trip[tip_amount] )", "Revenue", MONEY,
  "Card tips only — cash tips are not recorded anywhere in TLC data.");

M("Tolls", "SUM ( fact_trip[tolls_amount] )", "Revenue", MONEY, "Pass-through.");

M("Surcharges",
  "SUM ( fact_trip[extra] ) + SUM ( fact_trip[mta_tax] ) "
+ "+ SUM ( fact_trip[improvement_surcharge] ) + SUM ( fact_trip[congestion_surcharge] ) "
+ "+ SUM ( fact_trip[airport_fee] )", "Revenue", MONEY,
  "MTA, improvement, congestion and airport fees. Mostly pass-through, not operator revenue.");

M("Revenue per Trip", "DIVIDE ( [Total Revenue], [Trips] )", "Revenue", MONEY,
  "Target $26.86. Honest substitute for the charter's 'revenue per vehicle hour', "
+ "which is not derivable — TLC data has no vehicle.");

M("Refunds",
  "CALCULATE ( [Total Revenue], KEEPFILTERS ( fact_trip[total_amount] < 0 ) )",
  "Revenue", MONEY,
  "Negative by design. 115,869 disputes, voids and no-charges.");

M("Refund Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[total_amount] < 0 ) )", "Revenue", CNT, "");

M("Gross Revenue",
  "CALCULATE ( [Total Revenue], KEEPFILTERS ( fact_trip[total_amount] > 0 ) )",
  "Revenue", MONEY,
  "Before refunds. Gross minus Refunds = Total Revenue.");

// ===========================================================================
// Tips — scoped via the dimension attribute, never payment_type = 1 inline
// ===========================================================================
M("Card Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( dim_payment[is_tip_measurable] = TRUE ) )",
  "Tips", CNT, "");

M("Tip Rate % (card only)",
  "CALCULATE ( DIVIDE ( [Tips], [Fare Revenue] ), "
+ "KEEPFILTERS ( dim_payment[is_tip_measurable] = TRUE ), "
+ "KEEPFILTERS ( fact_trip[fare_amount] > 0 ) )", "Tips", PCT,
  "Target 22.40%. THE published tipping metric. Scope comes from the dimension "
+ "attribute so it is set once and cannot be mistyped (ADR-007).");

M("Avg Tip per Card Trip",
  "CALCULATE ( AVERAGE ( fact_trip[tip_amount] ), "
+ "KEEPFILTERS ( dim_payment[is_tip_measurable] = TRUE ) )", "Tips", MONEY, "");

M("Tip Rate % (UNSCOPED - do not publish)",
  "CALCULATE ( DIVIDE ( [Tips], [Fare Revenue] ), "
+ "KEEPFILTERS ( fact_trip[fare_amount] > 0 ) )", "Tips", PCT,
  "TRAP, KEPT DELIBERATELY. Reads 17.61% vs the correct 22.40% because cash tips "
+ "are absent and cash trips drag the denominator down. An unscoped tip rate is a "
+ "payment-method metric in disguise. Hidden; documented so it is not rediscovered.");

// ===========================================================================
// Distance & Duration
// ===========================================================================
M("Total Miles", "SUM ( fact_trip[trip_distance] )", "Distance & Duration", DEC2, "");

M("Median Trip Distance",
  "CALCULATE ( MEDIAN ( fact_trip[trip_distance] ), "
+ "KEEPFILTERS ( fact_trip[is_billable] = TRUE ) )", "Distance & Duration", DEC2,
  "Target 1.74 mi. MEDIAN, never AVERAGE — 122 rows out of 9.55M inflate the mean "
+ "4x and reverse findings (ADR-006). Slow on 9.5M rows; first candidate for tuning.");

M("Median Trip Duration (min)",
  "CALCULATE ( MEDIAN ( fact_trip[trip_duration_min] ), "
+ "KEEPFILTERS ( fact_trip[is_billable] = TRUE ) )", "Distance & Duration", "#,0.0",
  "Duration is NON-ADDITIVE. Average or median only; summing minutes is meaningless.");

M("Revenue per Mile",
  "CALCULATE ( DIVIDE ( [Total Revenue], [Total Miles] ), "
+ "KEEPFILTERS ( fact_trip[is_billable] = TRUE ) )", "Distance & Duration", MONEY,
  "Target $8.33. Excludes zero-distance trips, which destroy any per-mile ratio.");

M("Avg Speed (mph)",
  "CALCULATE ( DIVIDE ( [Total Miles], DIVIDE ( SUM ( fact_trip[trip_duration_min] ), 60 ) ), "
+ "KEEPFILTERS ( fact_trip[is_billable] = TRUE ), "
+ "KEEPFILTERS ( fact_trip[trip_duration_min] > 0 ) )", "Distance & Duration", DEC2,
  "Target 12.71 mph. A sanity check on the data as much as a business metric.");

M("Avg Trip Distance (DO NOT USE)", "AVERAGE ( fact_trip[trip_distance] )",
  "Distance & Duration", DEC2,
  "TRAP, KEPT DELIBERATELY. Reads 3.22 mi vs the correct median of 1.74 mi. "
+ "Hidden. Kept next to the correct version so the error stays documented.");

// ===========================================================================
// Segments
// ===========================================================================
M("Airport Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( dim_ratecode[is_airport] = TRUE ) )",
  "Segments", CNT, "Rate codes 2 (JFK) and 3 (Newark). Geography-free detection.");

M("Airport Revenue",
  "CALCULATE ( [Total Revenue], KEEPFILTERS ( dim_ratecode[is_airport] = TRUE ) )",
  "Segments", MONEY, "");

M("Airport Revenue %",
  "DIVIDE ( [Airport Revenue], CALCULATE ( [Total Revenue], REMOVEFILTERS ( dim_ratecode ) ) )",
  "Segments", PCT,
  "Target 11.74% from 3.49% of trips. REMOVEFILTERS on the denominator keeps the "
+ "percentage against TOTAL revenue even when a ratecode slicer is applied — "
+ "without it the measure returns 100% inside its own filter context.");

M("Airport Avg Fare", "DIVIDE ( [Airport Revenue], [Airport Trips] )", "Segments", MONEY,
  "Target $90.49 vs $26.86 overall. Airport is a structurally different business.");

M("Peak Hour Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( dim_time[is_peak] = TRUE ) )", "Segments", CNT, "");

M("Weekend Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( dim_date[is_weekend] = TRUE ) )", "Segments", CNT, "");

M("Adverse Weather Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( dim_weather_band[is_adverse] = TRUE ) )",
  "Segments", CNT,
  "In a Q1 window 'adverse' is dominated by Freezing, not rain. Compare within a "
+ "daypart — uncontrolled, the effect reverses.");

// ===========================================================================
// Data Quality — drives the observability report
// ===========================================================================
M("Flagged Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[dq_flag_count] > 0 ) )",
  "Data Quality", CNT, "");

M("Flagged Trip %", "DIVIDE ( [Flagged Trips], [Trips] )", "Data Quality", PCT,
  "Target 32.16%. Flagged does not mean bad — it means a rule was recorded.");

M("Null Block %",
  "DIVIDE ( CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_null_block] = TRUE ) ), [Trips] )",
  "Data Quality", PCT,
  "THE quality visual. By month it runs 4.73% -> 6.17% -> 11.90%: a phased vendor "
+ "rollout, on track to pass 25% within a year. A trend to monitor, not a number to check.");

M("Zero Distance %",
  "DIVIDE ( CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_zero_distance] = TRUE ) ), [Trips] )",
  "Data Quality", PCT, "");

M("Reconciliation Gap", "SUM ( fact_trip[total_residual] )", "Data Quality", MONEY,
  "total_amount minus the sum of its eight components. Target -$3,240,060.95. "
+ "Every residual is exactly a published surcharge amount (ADR-006).");

M("Unreconciled Trip %",
  "DIVIDE ( CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_total_mismatch] = TRUE ) ), [Trips] )",
  "Data Quality", PCT, "Target 27.84%.");

M("Non-Place Zone Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( fact_trip[is_non_place_zone] = TRUE ) )",
  "Data Quality", CNT, "LocationID 264 (Unknown) and 265 (Outside of NYC) are catch-alls.");

M("Unknown Ratecode Trips",
  "CALCULATE ( [Trips], KEEPFILTERS ( dim_ratecode[ratecode_sk] = -1 ) )",
  "Data Quality", CNT, "751,397 — the null block, whose rate code is not reported.");

// ===========================================================================
// Time Intelligence
// ===========================================================================
M("Revenue MTD", "TOTALMTD ( [Total Revenue], dim_date[date] )",
  "Time Intelligence", MONEY, "");

M("Revenue PY", "CALCULATE ( [Total Revenue], SAMEPERIODLASTYEAR ( dim_date[date] ) )",
  "Time Intelligence", MONEY,
  "CORRECTLY BLANK. The model holds one quarter; there is no prior year. Not a bug "
+ "- the reason to widen the data window before shipping a YoY visual.");

M("Revenue YoY %", "DIVIDE ( [Total Revenue] - [Revenue PY], [Revenue PY] )",
  "Time Intelligence", PCT, "Blank until the window spans a year boundary.");

M("Revenue Rolling 28d",
  "CALCULATE ( [Total Revenue], "
+ "DATESINPERIOD ( dim_date[date], MAX ( dim_date[date] ), -28, DAY ) )",
  "Time Intelligence", MONEY, "");

// ===========================================================================
// Zone Flow — role-playing dim_zone via the inactive relationship (ADR-011)
// ===========================================================================
M("Revenue by Dropoff Zone",
  "CALCULATE ( [Total Revenue], "
+ "USERELATIONSHIP ( fact_trip[dropoff_zone_sk], dim_zone[zone_sk] ) )",
  "Zone Flow", MONEY, "Activates the inactive dropoff relationship.");

M("Trips by Dropoff Zone",
  "CALCULATE ( [Trips], "
+ "USERELATIONSHIP ( fact_trip[dropoff_zone_sk], dim_zone[zone_sk] ) )",
  "Zone Flow", CNT, "");

M("Net Zone Flow", "[Trips by Dropoff Zone] - [Trips]", "Zone Flow", CNT,
  "Positive = the zone absorbs more trips than it originates, so vehicles accumulate "
+ "there. The closest batch data gets to the charter's 'idle vehicles' question — "
+ "a PROXY, not the real measure. The real one needs the telemetry stream (Phase 6b).");

// ===========================================================================
// Hide the two trap measures and every surrogate key
// ===========================================================================
foreach (var name in new[] { "Tip Rate % (UNSCOPED - do not publish)",
                             "Avg Trip Distance (DO NOT USE)" })
    if (Model.Tables["fact_trip"].Measures.Contains(name))
        Model.Tables["fact_trip"].Measures[name].IsHidden = true;

foreach (var table in Model.Tables)
    foreach (var col in table.Columns)
        if (col.Name.EndsWith("_sk") || col.Name == "trip_id" || col.Name == "row_hash")
            col.IsHidden = true;

// ===========================================================================
// Calculation group — 5 items instead of 46 x 5 hand-written variants
// ===========================================================================
if (!Model.Tables.Contains("Time Intelligence"))
{
    var cg = Model.AddCalculationGroup("Time Intelligence");
    cg.AddCalculationItem("Current", "SELECTEDMEASURE ()");
    cg.AddCalculationItem("MTD",     "TOTALMTD ( SELECTEDMEASURE (), dim_date[date] )");
    cg.AddCalculationItem("QTD",     "TOTALQTD ( SELECTEDMEASURE (), dim_date[date] )");
    cg.AddCalculationItem("PY",
        "CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( dim_date[date] ) )");
    cg.AddCalculationItem("YoY %",
        "VAR Cur = SELECTEDMEASURE () "
      + "VAR Prev = CALCULATE ( SELECTEDMEASURE (), SAMEPERIODLASTYEAR ( dim_date[date] ) ) "
      + "RETURN DIVIDE ( Cur - Prev, Prev )");
}

// ===========================================================================
// RLS — region managers see only their own borough (pickup side, ADR-011)
// ===========================================================================
if (!Model.Roles.Contains("Region Manager") && Model.Tables.Contains("security_borough"))
{
    var role = Model.AddRole("Region Manager");
    role.RowLevelSecurity[Model.Tables["dim_zone"]] =
        "dim_zone[borough] IN SELECTCOLUMNS ( "
      + "FILTER ( security_borough, security_borough[user_email] = USERPRINCIPALNAME () ), "
      + "\"b\", security_borough[borough] )";
    Model.Tables["security_borough"].IsHidden = true;
}

Info("Done. "
   + Model.Tables["fact_trip"].Measures.Count + " measures on fact_trip. "
   + "Now verify against docs/measure-targets.md, then add the two field parameters "
   + "in Power BI Desktop (Modeling > New parameter > Fields).");
