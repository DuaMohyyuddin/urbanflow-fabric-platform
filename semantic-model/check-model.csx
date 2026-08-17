/*
 * UrbanFlow — model check script
 *
 * Tabular Editor 2, C# Script tab. Read-only: reports which of the 46 expected
 * measures are present, which are missing, whether any unexpected measures
 * exist, and whether the calculation group and RLS role were created.
 *
 * Diagnostic for a partially-applied build-model.csx run — a script that errors
 * mid-execution leaves earlier measures in place, which is hard to spot in a
 * field list of 46 across eight folders.
 */

var expected = new System.Collections.Generic.Dictionary<string, string[]>
{
    { "Volume", new[] {
        "Trips", "Passengers", "Passengers per Trip", "Billable Trips", "Billable Trip %" } },

    { "Revenue", new[] {
        "Total Revenue", "Fare Revenue", "Tips", "Tolls", "Surcharges",
        "Revenue per Trip", "Refunds", "Refund Trips", "Gross Revenue" } },

    { "Tips", new[] {
        "Card Trips", "Tip Rate % (card only)", "Avg Tip per Card Trip",
        "Tip Rate % (UNSCOPED - do not publish)" } },

    { "Distance & Duration", new[] {
        "Total Miles", "Median Trip Distance", "Median Trip Duration (min)",
        "Revenue per Mile", "Avg Speed (mph)", "Avg Trip Distance (DO NOT USE)" } },

    { "Segments", new[] {
        "Airport Trips", "Airport Revenue", "Airport Revenue %", "Airport Avg Fare",
        "Peak Hour Trips", "Weekend Trips", "Adverse Weather Trips" } },

    { "Data Quality", new[] {
        "Flagged Trips", "Flagged Trip %", "Null Block %", "Zero Distance %",
        "Reconciliation Gap", "Unreconciled Trip %", "Non-Place Zone Trips",
        "Unknown Ratecode Trips" } },

    { "Time Intelligence", new[] {
        "Revenue MTD", "Revenue PY", "Revenue YoY %", "Revenue Rolling 28d" } },

    { "Zone Flow", new[] {
        "Revenue by Dropoff Zone", "Trips by Dropoff Zone", "Net Zone Flow" } },
};

var fact = Model.Tables["fact_trip"];
var report = new System.Text.StringBuilder();
int present = 0, missing = 0;

report.AppendLine("MEASURES");
report.AppendLine("========");

foreach (var folder in expected)
{
    var gaps = new System.Collections.Generic.List<string>();
    foreach (var name in folder.Value)
    {
        if (fact.Measures.Contains(name)) present++;
        else { missing++; gaps.Add(name); }
    }

    if (gaps.Count == 0)
        report.AppendLine("OK      " + folder.Key + "  (" + folder.Value.Length + "/"
                        + folder.Value.Length + ")");
    else
        report.AppendLine("MISSING " + folder.Key + "  ("
                        + (folder.Value.Length - gaps.Count) + "/" + folder.Value.Length
                        + ")  ->  " + string.Join(", ", gaps));
}

report.AppendLine();
report.AppendLine("Total expected : 46");
report.AppendLine("Present        : " + present);
report.AppendLine("Missing        : " + missing);
report.AppendLine("On fact_trip   : " + fact.Measures.Count + " measures in total");

// Anything on the table that is not in the expected list
var extras = new System.Collections.Generic.List<string>();
foreach (var m in fact.Measures)
{
    bool known = false;
    foreach (var f in expected) foreach (var n in f.Value) if (n == m.Name) known = true;
    if (!known) extras.Add(m.Name);
}
if (extras.Count > 0)
    report.AppendLine("Unexpected     : " + string.Join(", ", extras));

report.AppendLine();
report.AppendLine("OTHER OBJECTS");
report.AppendLine("=============");
report.AppendLine("Calculation group 'Time Intelligence' : "
                + (Model.Tables.Contains("Time Intelligence") ? "yes" : "NO"));
report.AppendLine("Role 'Region Manager'                 : "
                + (Model.Roles.Contains("Region Manager") ? "yes" : "NO"));
report.AppendLine("Table 'security_borough' loaded       : "
                + (Model.Tables.Contains("security_borough") ? "yes" : "NO"));
report.AppendLine("Table 'dim_date' rows are marked date : "
                + (Model.Tables.Contains("dim_date")
                   && Model.Tables["dim_date"].DataCategory == "Time" ? "yes" : "NO / unknown"));

Info(report.ToString());
