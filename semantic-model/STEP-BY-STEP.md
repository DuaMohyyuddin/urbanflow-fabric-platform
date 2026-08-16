# Step by step — Power BI Desktop mein data load karna

Yeh file khol kar Power BI ke saath **side by side** rakhein. Har step ek chhota
kaam hai. Koi step skip na karein.

**Kul waqt: ~20 minute** (jismein 3–5 minute sirf data load hone ka intezaar hai)

---

## STEP 0 — Pehle check karein ke files mojood hain

1. **File Explorer** kholein (Windows key + E)
2. Address bar mein yeh paste karein aur **Enter** dabayein:
   ```
   C:\dev\urbanflow-fabric-platform\exports
   ```
3. Aapko **9 files** nazar aani chahiye:

   - `dim_date.parquet`
   - `dim_payment.parquet`
   - `dim_ratecode.parquet`
   - `dim_time.parquet`
   - `dim_vendor.parquet`
   - `dim_weather_band.parquet`
   - `dim_zone.parquet`
   - `fact_trip.parquet` ← yeh sab se bari hai, ~550 MB
   - `fact_trip_daily_agg.parquet`

> **Agar folder khaali hai ya mojood nahi:** PowerShell kholein aur chalayein:
> ```
> cd C:\dev\urbanflow-fabric-platform
> .\.venv\Scripts\python.exe scripts\export_gold.py
> ```

---

## STEP 1 — Power BI Desktop kholein

1. **Start menu** → `Power BI Desktop` type karein → Enter
2. Agar koi welcome/sign-in screen aaye to usay **band** (X) kar dein
3. Ab aapke saamne khaali report canvas hoga

---

## STEP 2 — Power Query Editor kholein

1. Upar **`Home`** tab pe click karein (ribbon mein)
2. **`Transform data`** button dhoondein — beech mein hota hai, icon ek table
   aur pencil jaisa
3. Us button pe **seedha click** karein (dropdown arrow pe nahi)
4. Ek **naya window** khulega jiska naam hai **"Power Query Editor"**

> Ab hum sara kaam **isi naye window** mein karenge. Purana window peeche rehne dein.

---

## STEP 3 — Parameter banayein (sirf ek dafa)

Yeh folder ka raasta ek jagah rakhta hai, taake baad mein 10 jagah badalna na pare.

1. Power Query Editor mein, upar **`Home`** tab pe click karein
2. **`Manage Parameters`** button dhoondein (ribbon ke beech mein)
3. Us button ke **neeche wale chhote arrow** pe click karein
4. **`New Parameter`** chunein
5. Jo dialog khulega, usmein:

   | Kya bharna hai | Kya likhna hai |
   |---|---|
   | **Name** | `RepoRoot` |
   | **Type** | dropdown se `Text` chunein |
   | **Suggested Values** | `Any value` (jo default hai, waise hi rehne dein) |
   | **Current Value** | `C:\dev\urbanflow-fabric-platform` |

6. **`OK`** click karein
7. Left side ke panel mein `RepoRoot` naam ka item nazar aayega ✅

> **Dhyan:** `Current Value` mein path ke aakhir mein backslash **nahi** hona
> chahiye. Sahi: `C:\dev\urbanflow-fabric-platform`

---

## STEP 4 — Pehli query banayein (`fact_trip`)

Yeh sab se ahem hai. Baaqi 9 issi tarah banengi.

1. **`Home`** tab → **`New Source`** button pe click karein
2. Sab se neeche **`Blank Query`** chunein
3. Left panel mein `Query1` naam ka naya item ban jayega
4. **`Home`** tab → **`Advanced Editor`** button pe click karein
   *(ribbon ke daayein taraf, "Query" group mein)*
5. Ek text box khulega jismein pehle se kuch likha hoga:
   ```
   let
       Source = ""
   in
       Source
   ```
6. **Yeh sab select karein** (Ctrl+A) aur **delete** kar dein
7. Ab yeh **poora** copy karke paste karein:

```m
let
    Source  = Parquet.Document ( File.Contents ( RepoRoot & "\exports\fact_trip.parquet" ) ),
    Trimmed = Table.RemoveColumns ( Source, { "trip_sk", "trip_id", "pickup_ts", "dropoff_ts" } )
in
    Trimmed
```

8. Neeche **`Done`** button click karein
9. Thora intezaar karein — data preview aayega (sirf pehli kuch rows)
10. **Left panel** mein `Query1` pe **right-click** karein → **`Rename`** chunein
11. `fact_trip` type karein → **Enter** dabayein

✅ Pehli query mukammal.

---

## STEP 5 — Baaqi 9 queries banayein

Har query ke liye **wahi 11 steps** dohrayein jo STEP 4 mein thay — bas M code
aur naam badal jayega.

Har baar: `New Source` → `Blank Query` → `Advanced Editor` → sab delete → paste →
`Done` → right-click → `Rename`.

---

### Query 2 — naam: `fact_trip_daily_agg`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\fact_trip_daily_agg.parquet" ) )
in
    Source
```

### Query 3 — naam: `dim_date`

> ⚠️ **Iska code baaqi dimensions se alag hai — ek extra line hai.** Woh line
> unknown member (`date_sk = -1`) hata deti hai, kyunki uska `date` NULL hai aur
> Power BI ka "Mark as date table" NULL qubool nahi karta. Tafseel: ADR-012.

```m
let
    Source   = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_date.parquet" ) ),
    Calendar = Table.SelectRows ( Source, each [date_sk] <> -1 )
in
    Calendar
```

Iske baad `dim_date` mein **366 rows** hongi (367 nahi) — 2024 ke poore saal ke
din, koi NULL nahi, koi gap nahi.

### Query 4 — naam: `dim_time`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_time.parquet" ) )
in
    Source
```

### Query 5 — naam: `dim_zone`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_zone.parquet" ) )
in
    Source
```

### Query 6 — naam: `dim_vendor`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_vendor.parquet" ) )
in
    Source
```

### Query 7 — naam: `dim_payment`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_payment.parquet" ) )
in
    Source
```

### Query 8 — naam: `dim_ratecode`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_ratecode.parquet" ) )
in
    Source
```

### Query 9 — naam: `dim_weather_band`

```m
let
    Source = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_weather_band.parquet" ) )
in
    Source
```

### Query 10 — naam: `security_borough`

> **Dhyan:** iska folder alag hai — `semantic-model`, `exports` nahi.

```m
let
    Source  = Csv.Document (
                  File.Contents ( RepoRoot & "\semantic-model\security_borough.csv" ),
                  [ Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv ] ),
    Headers = Table.PromoteHeaders ( Source, [ PromoteAllScalars = true ] ),
    Typed   = Table.TransformColumnTypes ( Headers,
                  { { "user_email", type text }, { "borough", type text },
                    { "manager_name", type text } } )
in
    Typed
```

---

## STEP 6 — Check karein ke sab theek hai

Left panel mein ab yeh nazar aana chahiye:

- `RepoRoot` (parameter)
- `fact_trip`
- `fact_trip_daily_agg`
- `dim_date`
- `dim_time`
- `dim_zone`
- `dim_vendor`
- `dim_payment`
- `dim_ratecode`
- `dim_weather_band`
- `security_borough`

**Kisi bhi query ke saamne peela ya laal warning icon nahi hona chahiye.**

Ek ek query pe click karke dekhein ke right side mein data preview aa raha hai.

`fact_trip` pe click karein — neeche status bar mein column count dikhega:
**34 columns** hone chahiye.

---

## STEP 7 — Data load karein

1. **`Home`** tab → sab se baayein **`Close & Apply`** button
2. Us pe click karein (seedha button, dropdown nahi)
3. Ek progress window khulega

> ⏳ **Ab 3–5 minute lagenge.** `fact_trip` mein 9.5 million rows hain. Progress
> window mein rows count barhta nazar aayega. Machine thori slow ho sakti hai —
> yeh normal hai. Cancel na karein.

4. Jab khatam ho jaye, aap wapas main Power BI window mein aa jayenge

---

## STEP 8 — Confirm karein ke poora data aaya

1. Baayein taraf **Table view** ka icon click karein
   *(teen icons hain: Report, Table, Model — beech wala Table hai)*
2. Right panel mein **`fact_trip`** pe click karein
3. Neeche **status bar** dekhein — likha hoga:

   ```
   TABLE: fact_trip (9,546,890 rows)
   ```

✅ **Agar yeh number aa gaya, to poora data load ho chuka hai.**

Baaqi tables bhi check kar lein:

| Table | Rows |
|---|---:|
| `fact_trip` | 9,546,890 |
| `fact_trip_daily_agg` | 71,781 |
| `dim_date` | **366** (unknown member hata diya — ADR-012) |
| `dim_zone` | 267 |
| `dim_time` | 25 |
| `dim_weather_band` | 19 |
| `dim_payment` | 8 |
| `dim_ratecode` | 8 |
| `dim_vendor` | 4 |
| `security_borough` | 16 |

---

## STEP 9 — File save karein

1. **Ctrl + S** dabayein
2. Folder chunein: `C:\dev\urbanflow-fabric-platform\semantic-model`
3. Naam: `UrbanFlow`
4. **Save** click karein

---

## ✅ Ab kya hua

Data load ho gaya. **Abhi relationships nahi bane.**

**Agla file:** `STEP-BY-STEP-2.md` — relationships aur date table.

### Poora silsila

| File | Kya karega | Waqt |
|---|---|---|
| `STEP-BY-STEP.md` ← *abhi yeh* | 10 tables load | ~20 min |
| `STEP-BY-STEP-2.md` | 8 relationships + date table | ~15 min |
| `STEP-BY-STEP-3.md` | 46 measures + verification | ~25 min |
| *(agla)* | Field parameters, RLS test, PBIP save | ~20 min |

---

## Agar kuch ghalat ho jaye

| Masla | Hal |
|---|---|
| `Parquet.Document` red underline / error | Power BI Desktop purana hai. *Help → Check for updates* se update karein |
| `RepoRoot` not recognised | Parameter STEP 3 mein nahi bana, ya naam mein typo hai. Left panel mein check karein |
| `The key didn't match any rows` | Path galat hai. STEP 0 dobara karein aur exact folder path check karein |
| Query pe peela warning icon | Us query pe click karke right side mein error message parhein |
| Load bohot slow / hang | Normal hai `fact_trip` ke liye. 10 minute tak intezaar karein |
| `fact_trip` mein 38 columns aa gaye | `Table.RemoveColumns` wali line paste nahi hui. Advanced Editor mein dobara paste karein |
| Ghalti se query delete ho gayi | Koi masla nahi — STEP 4 dobara karke naye sire se bana lein |
