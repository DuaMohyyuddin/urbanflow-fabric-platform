# Manual Steps — everything a human has to do

**Created:** 2026-08-16 · **Covers:** Phases 4 → 9

This is the honest boundary of what can be automated in this project and what
cannot. Nothing here is a limitation of the design; it is the difference between
**text artefacts** (scriptable, reviewable, version-controlled) and **interactive
systems** (a GUI window, a browser session, a cloud tenant you own).

## The rule that decides which side something falls on

| Can be produced as code | Needs you |
|---|---|
| SQL, DAX, KQL, Python, YAML, JSON, Markdown | Clicking in a desktop GUI |
| Scripts that a tool executes (`.csx`, `.ps1`) | Signing in to a tenant with your credentials |
| Anything text-based and diffable | Anything in a web portal |
| Test suites and verification harnesses | Judging whether a chart *looks* right |
| | Recording video, posting publicly |

**Credentials are the hard line.** Fabric and Azure work needs authentication to
accounts you own. That is not an automation gap — it is correct, and you should
be suspicious of any tool that asks otherwise.

---

# Phase 4 — Semantic model

**Status: everything scriptable is done.** Specification, source data, 46
measures, calculation group, RLS role and verification targets all exist.

## Already prepared for you

| Artefact | What it is |
|---|---|
| `exports/*.parquet` | 9 Gold tables, 553 MB — regenerate with `python scripts/export_gold.py` |
| `semantic-model/power-query.md` | Copy-paste M for all ten queries + the cardinality analysis |
| `semantic-model/build-model.csx` | Tabular Editor script: 46 measures, folders, formats, descriptions, calc group, RLS role |
| `semantic-model/security_borough.csv` | RLS seed table — verified to cover all 8 boroughs in `dim_zone` |
| `docs/dax-catalog.md` | Every measure with its DAX and reasoning |
| `docs/measure-targets.md` | 39 known-correct totals to verify against |

## What you do — about 40 minutes

**1 · Install Tabular Editor 2** (free) — <https://github.com/TabularEditor/TabularEditor/releases>

Download **`TabularEditor.Installer.msi`**, not the portable zip. The installer
registers Tabular Editor in Power BI Desktop's *External Tools* ribbon, which
connects it to the open model in one click. The portable version works but you
have to attach to the Analysis Services instance manually — more steps, more to
go wrong.

**2 · Load the data into Power BI Desktop**

Two documents, pick one:

- **`semantic-model/STEP-BY-STEP.md`** — click-by-click, every button named.
  Open it beside Power BI and follow it. Start here if you have not done this before.
- **`semantic-model/power-query.md`** — the same M code with the reasoning and the
  cardinality analysis behind it.

Both use a `RepoRoot` parameter and Advanced Editor rather than clicking through
*Get Data* — faster, reproducible, and reviewable in Git.

Two things that the document covers and that are easy to get wrong:

- **Do not use *Get Data → Folder → Combine*.** The folder connector's
  auto-combine appends files into one table. You want ten separate tables.
- **`fact_trip` drops four columns at import** — `trip_id`, `trip_sk`,
  `pickup_ts`, `dropoff_ts`. Each is unique or near-unique per row (100%, 100%,
  50.6%, 50.6%), so VertiPaq cannot compress them, and **no measure references
  any of them**. Every other column has ≤ 0.3% cardinality. The semantic model is
  a consumption layer and is allowed to be narrower than the warehouse.

To be explicit, because it is a common misunderstanding: **`exports/` is the full
Gold layer, not a sample.** `fact_trip.parquet` holds all 9,546,890 trips.

**3 · Create the relationships** (Model view). **Eleven**, all many-to-one,
single direction, fact → dimension. Both facts share the conformed dimensions.

| From | To | Active |
|---|---|---|
| `fact_trip[date_sk]` | `dim_date[date_sk]` | ✔ |
| `fact_trip[time_sk]` | `dim_time[time_sk]` | ✔ |
| `fact_trip[pickup_zone_sk]` | `dim_zone[zone_sk]` | ✔ |
| `fact_trip[dropoff_zone_sk]` | `dim_zone[zone_sk]` | ✘ **inactive** |
| `fact_trip[vendor_sk]` | `dim_vendor[vendor_sk]` | ✔ |
| `fact_trip[payment_sk]` | `dim_payment[payment_sk]` | ✔ |
| `fact_trip[ratecode_sk]` | `dim_ratecode[ratecode_sk]` | ✔ |
| `fact_trip[weather_band_sk]` | `dim_weather_band[weather_band_sk]` | ✔ |
| `fact_trip_daily_agg[date_sk]` | `dim_date[date_sk]` | ✔ |
| `fact_trip_daily_agg[pickup_zone_sk]` | `dim_zone[zone_sk]` | ✔ |
| `fact_trip_daily_agg[ratecode_sk]` | `dim_ratecode[ratecode_sk]` | ✔ |

Then **hide every numeric column on `fact_trip_daily_agg`**, so nobody mixes a
raw aggregate value with a detail-fact measure in the same visual.

Leave `security_borough` with **no relationship at all** — the RLS expression
consults it, it is not joined.

**4 · Mark the date table** — select `dim_date` → *Table tools → Mark as date
table* → `dim_date[date]`. **Skip this and no time intelligence will work.**

**5 · Run the script**
- Save the `.pbix` first.
- *External Tools → Tabular Editor* (or open TE2 and connect to the running
  Desktop instance).
- Paste `semantic-model/build-model.csx` into the **C# Script** tab → **F5**.
- **File → Save** in Tabular Editor to push changes back to Desktop.

If the script errors, nothing is corrupted — fall back to pasting measures from
`docs/dax-catalog.md` by hand. That is exactly why it is a script and not a
hand-authored model file.

**6 · Verify — do not skip this**
Put a card visual on a blank page, clear all slicers, and check these against
`docs/measure-targets.md`:

| Measure | Must show |
|---|---|
| Trips | 9,546,890 |
| Total Revenue | $256,441,120.33 |
| Tip Rate % (card only) | 22.40% |
| Airport Revenue % | 11.74% |
| Median Trip Distance | 1.74 |

A mismatch means the DAX or a relationship is wrong — **not the data**. The Gold
layer has 12 invariants proving it is correct.

**7 · Add the two field parameters** — *Modeling → New parameter → Fields*.
(Scripting these is possible but fiddly; the GUI takes two minutes.)
- **Metric**: Trips, Total Revenue, Passengers, Revenue per Trip, Tip Rate % (card only), Airport Revenue %
- **View By**: `dim_zone[borough]`, `dim_zone[service_zone]`, `dim_time[daypart]`, `dim_ratecode[service_segment]`, `dim_weather_band[band_label]`, `dim_vendor[vendor_name]`

**8 · Test RLS** — *Modeling → View as → Other user* →
`brooklyn.manager@urbanflow.demo` + role *Region Manager*.
Expect Brooklyn only. **A Brooklyn→Manhattan trip stays visible** because RLS
filters the pickup side — that is ADR-011, not a bug.

**9 · Capture a performance baseline** — *View → Performance Analyzer → Start
recording*, interact with each visual, export the JSON to `docs/perf/`. Do this
**before** any tuning or the before/after table is worthless. Expect
`Median Trip Distance` to be the slowest.

**10 · Save as PBIP** — *File → Options → Preview features → Power BI Project* →
restart → *Save as* → `semantic-model/UrbanFlow.pbip`. Commit it. TMDL is text,
so model changes become reviewable diffs in a PR.

## Why I cannot do steps 2, 4, 7, 8, 9, 10

Power BI Desktop is a Windows GUI application with **no headless or command-line
mode** for model authoring. There is no API to click a menu.

**I could have hand-written the `.pbip`/TMDL** — it is a text format. I chose not
to, and the reason is worth repeating in an interview: *I cannot validate it
without opening Desktop, and one syntax error means Desktop refuses the entire
project.* A Tabular Editor script runs against a model you built, so its worst
failure is a harmless error message. **Reversible beats fast.**

---

# Phase 5 — Reports

## I can do

- Report specifications: which visual answers which decision, layout, interactions
- The **TopoJSON conversion script** for the zone shapefile (that is code)
- Theme JSON (colours, fonts, accessibility contrast ratios)
- Any DAX the visuals need

## You must do

| Step | Why |
|---|---|
| Build the four report pages | Canvas layout is GUI-only |
| Bookmarks, drill-through, sync slicers, tooltips | GUI-only |
| Mobile layout | GUI-only |
| **Judge whether it looks right** | Genuinely a human judgement — I cannot see the rendered canvas |
| Accessibility pass: tab order, alt text | Alt text I can draft; setting it is GUI |
| Screenshots for the README | Requires a rendered screen |

**The zone map is the one real risk.** The TLC shapefile has to become TopoJSON
for the Power BI shape map visual, and shape maps are finicky about property
names matching your `LocationID`. Budget half a day, and expect the first
attempt to render blank. I can write the conversion script; you will have to
iterate on the visual.

---

# Phase 6a — Fabric migration

**This is where the 60-day trial clock starts. Do not activate before you are
ready to work.** It cannot be paused (ADR-002).

## I can do

- All Spark SQL / PySpark notebook code, ported from `sql/*.sql`
- Pipeline JSON definitions and the metadata control table schema
- The watermark incremental-load logic
- Fabric REST API deployment scripts
- **Port verification** — the 31 invariants and 39 measure targets transfer verbatim

## You must do

| Step | Why |
|---|---|
| Activate the Fabric trial | Your tenant, your credentials |
| Create workspaces (Dev / Test / Prod) | Web portal |
| Create the Lakehouse and Warehouse | Web portal |
| Upload files / create OneLake shortcuts | Web portal |
| Run the notebooks and pipelines | Needs live capacity |
| Set capacity settings, domains | Admin portal |

**The order that protects you:** port Bronze → Silver first and re-run the Silver
invariants. If S1–S12 pass on Fabric, the port is faithful. Only then do Gold,
then re-check G1–G12, then the 39 measure targets. **Three checkpoints, each one
provable.** That is why the model was built locally first (ADR-010).

---

# Phase 6b — Real-time

## I can do

- `streaming/producer.py` — the whole event producer with configurable rate and injected anomalies
- All KQL: table schemas, update policies, materialized views, retention/caching
- `series_decompose_anomalies` queries for anomaly detection
- The pytest suite for the producer

## You must do

| Step | Why |
|---|---|
| Create the Eventstream and connect the custom app endpoint | Web portal |
| Create the Eventhouse / KQL database | Web portal |
| Build the real-time dashboard | GUI canvas |
| Create the Activator rule and connect Teams/email | Web portal + your Teams tenant |
| Run the producer during a demo | You control when it runs — **it burns CU continuously** |

---

# Phase 6c — Direct Lake

## I can do

- The Import vs Direct Lake comparison methodology and the write-up structure
- Any DAX retuning
- **Re-verification against the same 39 targets**

## You must do

Publish, switch storage mode, configure the semantic model in the service, test
RLS in the service (different from Desktop), capture Performance Analyzer numbers
again. All portal or Desktop.

---

# Phase 7 — AI

## I can do

- The whole forecast notebook: SparkML/Prophet, MLflow tracking, write-back to Gold
- The RAG pipeline: chunking, embedding, retrieval, prompt construction
- The NL→DAX/KQL agent with guardrails (allow-list, read-only, injection tests)
- **The eval harness** — golden question set, accuracy and groundedness scoring
- The synthetic SOP corpus

## You must do

| Step | Why |
|---|---|
| Create Azure OpenAI / AI Search resources | Your subscription, your credentials |
| Provide API keys | Never share these in a chat — put them in `.env`, which is gitignored |
| Set the Azure budget alert | Portal |
| Tear the resources down afterwards | Portal — **this is the one that costs money if forgotten** |

---

# Phase 8 — Governance and CI/CD

## I can do

- `.github/workflows/*.yml`
- Fabric REST API deploy scripts
- `docs/governance.md`, `docs/runbook.md`, the access matrix, the cost model table

## You must do

Connect the workspace to Git, create the deployment pipeline and its rules, apply
sensitivity labels, request endorsement, capture the lineage screenshot, install
the capacity metrics app. All portal, all tied to your tenant identity.

---

# Phase 9 — Packaging

## I can do

README, blog post drafts, CV bullet text, the demo script/storyboard.

## You must do

Record the Loom video, publish to LinkedIn, publish the report to web, take every
screenshot. **All of it is you being visible — which is the entire point of the
phase.**

---

# Summary — the five things only you can ever do

1. **Sign in.** Every Fabric, Azure and Power BI service action needs your identity.
2. **Click a GUI.** Power BI Desktop, Tabular Editor's interface, the Fabric portal.
3. **Look at it.** Whether a chart reads well is human judgement.
4. **Spend money.** Activating the trial, creating Azure resources, tearing them down.
5. **Be the person.** Video, posts, interviews.

Everything else — every line of SQL, DAX, KQL, Python, YAML, every spec, every
test, every ADR — is text, and text is automatable, reviewable and diffable.

**That split is itself a good interview answer** when someone asks how you used
AI on this project: *"For anything that produces a reviewable artefact. Not for
the decisions, the judgement calls, or the things that needed my credentials."*
