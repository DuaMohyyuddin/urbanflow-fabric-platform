# Step by step 3 — 46 measures banana aur verify karna

**Pehle `STEP-BY-STEP-2.md` mukammal karein.** Relationships ban chuki hon aur
borough test pass ho chuka ho.

**Kul waqt: ~25 minute**

Yahan hum ek script chalayenge jo **46 measures ek saath** bana degi — display
folders, format strings aur descriptions ke saath. Haath se banane mein 2 ghante
lagte aur ek-do jagah typo hone ka pura imkaan tha.

---

## STEP 1 — Tabular Editor 2 install karein (free)

1. Browser mein yeh kholein:
   <https://github.com/TabularEditor/TabularEditor/releases>
2. Sab se upar wali release mein **`Assets`** pe click karein (expand hoga)
3. **`TabularEditor.Installer.msi`** download karein

   > ⚠️ **`TabularEditor.Portable.zip` nahi.** Installer wala Power BI ke
   > *External Tools* ribbon mein khud register ho jata hai — ek click mein
   > connect. Portable mein manually connect karna parta hai.

4. Download hone ke baad us **.msi file pe double-click** karein
5. Next → Next → Install → Finish (koi settings badalne ki zaroorat nahi)

---

## STEP 2 — Power BI Desktop restart karein

> Yeh zaroori hai. Restart ke bagair External Tools ribbon mein Tabular Editor
> nazar nahi aayega.

1. Power BI Desktop **band** karein (agar save nahi kiya to pehle Ctrl+S)
2. Dobara **kholein**
3. Apni file kholein: `C:\dev\urbanflow-fabric-platform\semantic-model\UrbanFlow.pbix`
4. Upar ribbon mein ab ek naya tab hona chahiye: **`External Tools`**

   ✅ Agar `External Tools` tab nazar aa gaya — theek hai
   ❌ Agar nahi aaya — STEP 1 dobara karein, ya neeche troubleshooting dekhein

---

## STEP 3 — Script file kholein

1. **File Explorer** kholein (Windows key + E)
2. Address bar mein paste karein:
   ```
   C:\dev\urbanflow-fabric-platform\semantic-model
   ```
3. **`build-model.csx`** file pe **right-click** karein
4. **`Open with`** → **`Notepad`** chunein
   *(ya VS Code, jo bhi ho)*
5. **Ctrl + A** (sab select) phir **Ctrl + C** (copy)
6. Notepad khula rehne dein

---

## STEP 4 — Tabular Editor kholein

1. Power BI Desktop mein **`External Tools`** tab pe click karein
2. **`Tabular Editor`** button pe click karein
3. Ek naya window khulega — Tabular Editor
4. Baayein taraf aapko model ka tree nazar aayega: `Tables`, `Relationships`,
   `Roles` waghera

> Tabular Editor **usi model se juda hua hai** jo Power BI mein khula hai.
> Jo bhi yahan change hoga, wahan chala jayega.

---

## STEP 5 — Script paste karke chalayein

1. Tabular Editor ke **beech wale hisse** mein tabs hain — **`C# Script`** tab
   dhoondein aur us pe click karein

   > Agar `C# Script` tab nazar nahi aa raha: upar menu mein **`View`** →
   > **`C# Script`** pe tick lagayein

2. Us khaali text area pe click karein
3. **Ctrl + V** — poori script paste ho jayegi (~350 lines)
4. Ab **F5** dabayein (ya upar ▶ play button)
5. 2–5 second lagenge

**Neeche ek message aana chahiye:**
```
Done. 46 measures on fact_trip. Now verify against docs/measure-targets.md ...
```

✅ Script chal gayi.

---

## STEP 6 — Changes ko Power BI mein bhejein

> **Yeh step bhoolna sab se aam ghalti hai.** Script ne changes Tabular Editor ke
> andar kiye hain — abhi Power BI mein nahi gaye.

1. Tabular Editor mein **`File`** menu → **`Save`**
   *(ya sirf **Ctrl + S**)*
2. Thora intezaar karein
3. **Power BI Desktop** pe wapas jayein
4. Right panel (Data pane) mein **`fact_trip`** ko expand karein
5. Ab aapko **folders** nazar aane chahiyein:

   - 📁 Data Quality
   - 📁 Distance & Duration
   - 📁 Revenue
   - 📁 Segments
   - 📁 Time Intelligence
   - 📁 Tips
   - 📁 Volume
   - 📁 Zone Flow

✅ Agar yeh 8 folders nazar aa gaye — measures ban chuke hain.

---

## STEP 7 — VERIFY (yeh sab se ahem step hai)

Ab check karte hain ke measures **sahi numbers** de rahe hain.

1. **Report view** pe jayein (baayein pehla icon)
2. Canvas pe khaali jagah click karein
3. Right panel se **`fact_trip` → `Volume` → `Trips`** pe **tick** lagayein
4. Ek table visual banega
5. Us visual ko select rakhte hue, **Visualizations** panel mein **`Card`**
   visual chunein (ek bara number dikhane wala)

Ab ek ek karke yeh 5 measures check karein. Har baar card pe se purana measure
hata kar naya lagayein:

| Measure | Folder | **Aana chahiye** |
|---|---|---:|
| `Trips` | Volume | **9,546,890** |
| `Total Revenue` | Revenue | **$256,441,120.33** |
| `Tip Rate % (card only)` | Tips | **22.40%** |
| `Airport Revenue %` | Segments | **11.74%** |
| `Median Trip Distance` | Distance & Duration | **1.74** |

> ⚠️ **Card pe koi slicer ya filter nahi hona chahiye.** Blank page pe akela card.

### Agar number match kar gaya ✅

Model bilkul theek hai. Yeh numbers `docs/measure-targets.md` se aaye hain, jo
DuckDB se SQL se compute kiye gaye thay. **Do alag engines ka jawab ek jaisa hai
— matlab model correct hai.**

### Agar number match nahi kiya ❌

| Kya dikha | Kya masla hai |
|---|---|
| `Trips` sahi lekin `Total Revenue` galat | `total_amount` column import nahi hua ya type badal gaya |
| `Tip Rate %` blank | `dim_payment` relationship missing hai |
| `Airport Revenue %` = 100% | `dim_ratecode` relationship missing hai |
| `Median Trip Distance` blank/error | `fact_trip[is_billable]` column missing hai |
| Sab kuch blank | Relationships nahi bani — `STEP-BY-STEP-2.md` dobara karein |

**Data pe shak na karein.** Gold layer ke 12 invariants pass hain aur 85 tests
pass hain. Masla hamesha relationship ya import mein hoga.

---

## STEP 8 — Baaqi measures pe nazar daalein

Verify hone ke baad, thora explore karein:

1. `Data Quality` folder → **`Null Block %`** → card pe lagayein → **7.87%**
2. Ab is card ke saath ek chart banayein:
   - Naya visual: **Line chart**
   - X-axis: `dim_date` → `year_month`
   - Y-axis: `fact_trip` → `Data Quality` → `Null Block %`

   Aapko woh **charhta hua trend** nazar aayega: 4.73% → 6.17% → 11.90%

> Yeh model ka sab se qeemti visual hai. Yeh dikhata hai ke ek vendor ka data
> quality issue **waqt ke saath barh raha hai** — aur agle 12 mahine mein 25% se
> upar ja sakta hai.

3. Ek aur test — **`Revenue PY`** card pe lagayein → **blank aayega**

   ✅ **Yeh sahi hai, bug nahi.** Model mein sirf ek quarter ka data hai, pichla
   saal hai hi nahi. Isi liye time intelligence ke liye data window barhana parega.

---

## STEP 9 — Save karein

**Ctrl + S** Power BI Desktop mein.

---

## ✅ Ab kya hua

- 46 measures 8 folders mein
- Time Intelligence calculation group
- Region Manager RLS role
- 5 measures verify ho chuke DuckDB ke against

**Yeh Phase 4 ka core mukammal hai.**

Ab bacha hai (aglay file mein): 2 field parameters, RLS test, performance
baseline, aur PBIP format mein save karna.

---

## Agar kuch ghalat ho jaye

| Masla | Hal |
|---|---|
| `External Tools` tab nazar nahi aa raha | Power BI restart karein. Phir bhi nahi to `.msi` dobara install karein |
| Tabular Editor khulta hai lekin model khaali | Power BI mein file khuli honi chahiye. Dono ek saath chalne chahiyein |
| `C# Script` tab nahi hai | Menu `View` → `C# Script` pe tick lagayein |
| Script error deta hai | Error message parhein. Aksar wajah: relationship missing, ya table ka naam ghalat (case-sensitive hai) |
| Script chal gayi lekin Power BI mein measures nahi | **STEP 6 bhool gaye** — Tabular Editor mein Ctrl+S karna hai |
| `security_borough` table nahi mili, role nahi bana | Woh query load nahi hui. Script baaqi sab bana deti hai, sirf role skip hoga |
| Script dobara chalani pare | Chala dein — idempotent hai, duplicate measures nahi banenge |
| Measures to bane lekin format ghalat (e.g. 0.224 instead of 22.40%) | Script ne format set kiya hai; agar nahi laga to measure select karke `Measure tools` → `Format` → `Percentage` |
