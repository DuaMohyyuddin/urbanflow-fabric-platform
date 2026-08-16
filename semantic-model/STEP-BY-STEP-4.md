# Step by step 4 — Phase 4 mukammal karna

**Pehle `STEP-BY-STEP-3.md` mukammal karein.** 46 measures ban chuke hon aur
5 targets verify ho chuke hon.

**Kul waqt: ~30 minute**

Chaar kaam: field parameters, RLS test, performance baseline, aur PBIP save.

---

## STEP 1 — Field parameters (2 banane hain)

Field parameter ek slicer deta hai jis se user **khud chun sakta hai** ke chart
mein kaun sa measure ya kaun si dimension dikhe. Ek chart, chhe sawal.

### Parameter 1: `Metric`

1. Upar **`Modeling`** tab pe click karein
2. **`New parameter`** button → **`Fields`** chunein
3. Dialog khulega:
   - **Name**: `Metric`
   - **`Add slicer to this page`** — tick laga rehne dein
4. Neeche fields ki list hai. `fact_trip` expand karke yeh **chhe** tick karein:

   | Folder | Measure |
   |---|---|
   | Volume | `Trips` |
   | Revenue | `Total Revenue` |
   | Volume | `Passengers` |
   | Revenue | `Revenue per Trip` |
   | Tips | `Tip Rate % (card only)` |
   | Segments | `Airport Revenue %` |

5. **`Create`** click karein
6. Canvas pe ek slicer aa jayega

### Parameter 2: `View By`

1. Phir se **`Modeling`** → **`New parameter`** → **`Fields`**
2. **Name**: `View By`
3. Yeh **chhe columns** tick karein (measures nahi, columns):

   | Table | Column |
   |---|---|
   | `dim_zone` | `borough` |
   | `dim_zone` | `service_zone` |
   | `dim_time` | `daypart` |
   | `dim_ratecode` | `service_segment` |
   | `dim_weather_band` | `band_label` |
   | `dim_vendor` | `vendor_name` |

4. **`Create`** click karein

### Test karein

1. Canvas pe ek chart daalein — **`Clustered column chart`** ya
   **`Clustered bar chart`**, dono chalenge

2. Ab fields daalein. **Yeh usool yaad rakhein:**

   > **`View By` hamesha wahan jayega jahan naam/category aate hain.
   > `Metric` hamesha wahan jahan number aate hain.**

   | Visual | Category well | Values well |
   |---|---|---|
   | **Column chart** (khari bars) | **X-axis** ← `View By` | **Y-axis** ← `Metric` |
   | **Bar chart** (leti bars) | **Y-axis** ← `View By` | **X-axis** ← `Metric` |

   Build pane mein pehchan yeh hai: jo well **sab se upar** likha ho, wahi
   category well hai.

   > ⚠️ **Ulta daal diya to chart bilkul khaali rahega — koi error nahi aayega.**
   > Yeh sab se aam confusion hai. Chart khaali dikhe to sab se pehle yehi check
   > karein.

### Pehle: slicers page pe hain?

Field parameter **apne aap kuch nahi dikhata** — woh sirf ek khaali jagah hai.
Slicer hi batata hai ke us jagah mein kaun sa field rakhna hai. Agar chart khaali
hai, sab se pehli wajah yehi hoti hai ke slicers page pe nahi.

**Slicer add karne ka tareeqa:**

1. Canvas pe **khaali jagah** pe click karein (kisi visual pe nahi)
2. Visualizations panel mein **`List slicer`** icon chunein
3. Data panel mein **`Metric`** table expand karein → andar wale **`Metric`**
   column pe tick lagayein
4. Yehi dobara karein **`View By`** ke liye

> **Kaun sa slicer?** Naye Power BI versions mein purana ek "Slicer" kai visuals
> mein tor diya gaya hai:
>
> | Visual | Theek hai? |
> |---|---|
> | **`List slicer`** | ✅ **Yehi** — classic slicer ka seedha replacement |
> | `Button slicer` | Chalega, tabs jaisa; settings alag jagah hain |
> | `Slider` | ❌ Sirf numbers/dates ke liye |
> | `Text slicer` | ❌ Woh search box hai |
>
> Purane version mein sirf ek **`Slicer`** ho to woh bhi wahi hai.

### Slicer se value kaise select karein

Canvas pe do slicers hain (`Metric` aur `View By`). Value chunne ke liye:

| Kya karna hai | Kaise |
|---|---|
| **Ek value select** | Slicer mein us value ke **naam pe seedha click** |
| **Select hataana** | Usi value pe **dobara click** (toggle hai) |
| **Ek se zyada select** | **Ctrl dabaye rakh kar** click |
| **Sab clear karna** | Slicer ke upar daayein kone mein **eraser (rubber) icon** |

> ⚠️ **Agar kuch bhi select nahi hai to Power BI SAB dikhata hai** — chart mein
> chhe ke chhe measures ek saath aa jayenge aur gadbad lagega. Yeh kharabi nahi,
> default behaviour hai.

### Zaroori setting — `Metric` slicer ko single-select karein

Metric slicer pe do measures ek saath select ho jayein to chart bekaar ho jata
hai (Trips 9.5 million aur Tip Rate 22% ek hi axis pe). Isay rokein:

1. **`Metric` slicer** pe click karke usay select karein
2. Right side **Visualizations** panel mein **paint brush** icon
   (**`Format your visual`**) pe click karein
3. **`Visual`** tab chunein
4. **`Slicer settings`** ko expand karein
5. Andar **`Selection`** ko expand karein
6. **`Single select`** ka toggle **On** kar dein

Ab ek waqt mein sirf ek metric select hoga, aur kam se kam ek hamesha selected
rahega.

> `View By` slicer pe yeh **na** karein — wahan kabhi kabhi do dimensions ek
> saath dekhna kaam aata hai.

### Slicer ko dropdown bana dein (jagah bachane ke liye)

1. Slicer select karein
2. Uske **upar daayein kone** mein ek chhota **▼ arrow** aayega — us pe click
3. **`Dropdown`** chunein (default `List` hota hai)

### Ab test karein

Dono slicers se options badal kar dekhein — chart har baar badalna chahiye.

✅ Ek chart, 6 × 6 = **36 alag sawalon ka jawab.**

> Yeh PL-300 ka examinable topic hai, aur report page count bhi kam rakhta hai.

### Agar chart badal nahi raha

| Masla | Wajah |
|---|---|
| **Chart bilkul khaali, dono slicers mein selection hai** | **`Metric` aur `View By` ulti jagah pe hain.** Category well mein `View By`, values well mein `Metric` — upar wali table dekhein |
| Slicer click karne pe chart wesa hi | Slicer aur chart **alag pages** pe hain — dono ek page pe hone chahiyein |
| Chart khaali ho jata hai | Kisi ek slicer mein kuch select nahi |
| Bar chart mein sirf ek hi bar | `View By` mein koi dimension select nahi hui |
| Numbers ajeeb lag rahe hain | Ek se zyada metrics select hain — single-select on karein |

> **Pehli row sab se aam hai.** Power BI ulta daalne pe koi error nahi deta — bas
> khaali chart dikhata hai. Isi liye field parameters set karne ke baad hamesha
> pehle `Total Revenue` + `borough` se test karein, kyunki uske numbers aap ko
> pehle se maloom hain (Manhattan = 193,813,130.49).

---

## STEP 2 — RLS test karein

Ab check karte hain ke Region Manager role sahi kaam kar raha hai.

### Pehle: role mojood hai?

1. **`Modeling`** tab → **`Manage roles`**
2. Left side mein **`Region Manager`** nazar aana chahiye
3. Us pe click karein — `dim_zone` ke saamne ek DAX expression hogi

   ❌ **Agar role nahi hai:** `security_borough` table load nahi hui thi jab
   script chali. Table load karein, phir `build-model.csx` dobara chalayein.

4. **`Save`** ya **`Cancel`** karke band karein

### Ab test

1. Canvas pe ek **table visual** banayein:
   - `dim_zone` → `borough`
   - `fact_trip` → Volume → `Trips`
   - `fact_trip` → Revenue → `Total Revenue`

2. Abhi **8 rows** dikhengi, total **9,546,890 trips**

3. **`Modeling`** tab → **`View as`** button
4. Dialog mein:
   - **`Other user`** ka checkbox tick karein
   - Us ke box mein likhein: `brooklyn.manager@urbanflow.demo`
   - Neeche **`Region Manager`** role ka checkbox bhi tick karein
5. **`OK`** click karein

**Ab jo dikhna chahiye:**

| borough | Trips | Total Revenue |
|---|---:|---:|
| Brooklyn | **97,110** | **3,117,925.16** |

Sirf **ek row**. Baaqi 7 boroughs gayab.

6. Upar ek peeli patti aayegi: *"Now viewing as: Region Manager"*
7. Us patti mein **`Stop viewing`** click karein

### Doosra test — director

Wahi karein lekin email badal dein: `nyc.director@urbanflow.demo`

**Ab poore 8 boroughs aur 9,546,890 trips dikhne chahiyein** — kyunki
`security_borough.csv` mein director ke liye saari 8 rows hain.

### Ek baat jo aapko interview mein poochi ja sakti hai

Brooklyn manager ko woh trips bhi nazar aati hain jo **Brooklyn se Manhattan**
gayi thin. Kyun?

Kyunki RLS `dim_zone` ko filter karta hai, aur `dim_zone` fact tak **pickup**
wale active relationship se pahunchti hai. Dropoff wali relationship inactive hai.

**Yeh bug nahi, faisla hai** (ADR-011): region manager us demand ka malik hai jo
uske borough se **shuru** hoti hai. Yeh docs mein likha hua hai taake pehla RLS
test dekh kar koi ise kharabi na samjhe.

---

## STEP 3 — Performance baseline lein

> **Yeh tuning se PEHLE karna hai.** Baad mein karenge to "before/after" number
> hi nahi bachega.

1. Ek naya report page banayein (neeche **`+`**)
2. Us pe **6 visuals** daalein — mukhtalif tarah ke:
   - Card: `Total Revenue`
   - Card: `Median Trip Distance` ← **yeh sab se slow hoga**
   - Bar chart: `dim_zone[borough]` × `Trips`
   - Line chart: `dim_date[year_month]` × `Null Block %`
   - Table: `dim_ratecode[service_segment]` × `Airport Revenue %`
   - Matrix: `dim_time[daypart]` × `dim_date[day_name]` × `Trips`

3. **`View`** tab → **`Performance Analyzer`**
4. Right side panel khulega → **`Start recording`**
5. **`Refresh visuals`** click karein
6. Har visual ka time nazar aayega (milliseconds mein)
7. **`Export`** click karein → save karein:
   ```
   C:\dev\urbanflow-fabric-platform\docs\perf\baseline-import.json
   ```

   > `docs\perf` folder nahi hai to File Explorer mein bana lein

8. Sab se slow visual ka naam aur time **note kar lein** — woh aapka
   optimisation target hai

**Umeed:** `Median Trip Distance` sab se slow hoga. `MEDIAN` 9.5M rows pe mehnga
hai — yeh `docs/dax-catalog.md` mein pehle se likha hua hai.

---

## STEP 4 — Model ka size measure karein (optional lekin qeemti)

1. **DAX Studio** install karein (free): <https://daxstudio.org>
2. Power BI Desktop → **`External Tools`** → **`DAX Studio`**
3. Upar **`Advanced`** tab → **`View Metrics`**
4. **`Summary`** tab mein **Total Size** nazar aayega
5. **`Columns`** tab mein har column ka size — sab se bara upar

Yeh number `docs/perf/` mein likh lein.

> **Yeh aapke liye ek asli "before/after" number hai.** Humne import ke waqt
> chaar columns (`trip_id`, `trip_sk`, `pickup_ts`, `dropoff_ts`) hataye thay
> kyunki har ek ki har value unique thi. Agar dekhna hai ke kitna faida hua, to
> `fact_trip` query se `Table.RemoveColumns` wali line hata kar dobara load
> karein aur size compare karein.
>
> CV bullet: *"Cut semantic model size X% by profiling column cardinality before
> import and removing four columns no measure referenced."*

---

## STEP 5 — PBIP format mein save karein

Abhi aapki file `.pbix` hai — ek **binary**. Git usay diff nahi kar sakta, to
model badalne pe sirf *"binary file changed"* nazar aata hai.

**PBIP** wahi model **text** (TMDL) mein rakhta hai — har measure aur relationship
ka change PR mein parha ja sakta hai.

1. **`File`** → **`Options and settings`** → **`Options`**
2. Baayein list mein neeche **`Preview features`** pe click karein
3. **`Power BI Project (.pbip) save option`** ka checkbox tick karein
4. **`OK`**
5. **Power BI Desktop band karke dobara kholein** (zaroori hai)
6. Apni `.pbix` file dobara kholein
7. **`File`** → **`Save as`**
8. Neeche **`Save as type`** dropdown se **`Power BI project files (*.pbip)`** chunein
9. Folder: `C:\dev\urbanflow-fabric-platform\semantic-model`
10. Naam: `UrbanFlow`
11. **`Save`**

Ab us folder mein yeh ban jayega:

```
semantic-model\
    UrbanFlow.pbip
    UrbanFlow.Report\
    UrbanFlow.SemanticModel\
        definition\
            tables\          ← har table ek .tmdl text file
            relationships.tmdl
            model.tmdl
```

12. `UrbanFlow.SemanticModel\definition\tables\fact_trip.tmdl` ko Notepad mein
    kholein — aapko apne saare measures **text** ki shakal mein nazar aayenge

✅ **Yeh Git mein commit hoga, aur diffs parhe ja sakenge.**

---

## STEP 6 — Aakhri checklist

Sab tick ho gaya to Phase 4 mukammal hai:

| # | Cheez | Kaise check karein |
|---|---|---|
| 1 | 10 tables load | Data pane mein ginein |
| 2 | 11 relationships, 1 inactive | Model view — ek dotted line |
| 3 | `dim_date` = 366 rows, date table marked | Right-click → tick |
| 4 | 46 measures, 8 folders | Field list |
| 5 | 5 targets verify | `Trips` = 9,546,890 |
| 6 | Aggregate ke columns hidden | Field list mein nazar na aayein |
| 7 | 2 field parameters | `Metric` aur `View By` |
| 8 | RLS test pass | Brooklyn = 97,110 trips |
| 9 | Performance baseline saved | `docs\perf\baseline-import.json` |
| 10 | PBIP saved | `.tmdl` files mojood |

---

## STEP 7 — Git mein commit karein

PowerShell kholein:

```powershell
cd C:\dev\urbanflow-fabric-platform
git add -A
git status
```

`git status` mein check karein ke **`UrbanFlow.pbix` nazar NA aaye** (woh
gitignored hai) lekin `.tmdl` files nazar aayein.

Phir commit karein.

---

## ✅ Phase 4 mukammal

Aap ke paas ab hai:

- Ek verified semantic model — 46 measures, jinme se 5 DuckDB ke against
  **penny tak** match kiye gaye
- Calculation group, field parameters, dynamic RLS
- Performance aur size ka baseline
- Model **text** ki shakal mein Git mein

**Agla:** Phase 5 — chaar reports. Us mein ek asli challenge hai: TLC ka
shapefile TopoJSON mein convert karna zone map ke liye. Woh script main likh
dunga.
