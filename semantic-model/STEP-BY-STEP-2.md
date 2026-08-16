# Step by step 2 — Relationships aur date table

**Pehle `STEP-BY-STEP.md` mukammal karein.** Data load ho chuka hona chahiye
(`fact_trip` = 9,546,890 rows).

**Kul waqt: ~15 minute**

> ⚠️ **Yeh sab se nazuk step hai.** Ek relationship ghalat hui to saare 46
> measures ghalat numbers denge — aur error kahin nahi aayega, bas numbers galat
> honge. Isi liye aakhir mein verification zaroori hai.

---

## STEP 1 — Model view kholein

1. Power BI Desktop mein, **baayein taraf** teen icons hain (upar se neeche):

   | Icon | Naam |
   |---|---|
   | Chart jaisa | **Report** view |
   | Table/grid jaisa | **Table** view |
   | Boxes aur lines jaisa | **Model** view ← yeh chahiye |

2. **teesre icon** (Model view) pe click karein
3. Ab aapko sab tables boxes ki shakal mein nazar aayengi

---

## STEP 2 — Purani (auto-detect) relationships delete karein

> **Yeh step skip na karein.** Power BI load karte waqt khud se relationships
> bana deta hai — aur woh aksar ghalat hoti hain. Pehle sab saaf karein.

1. Upar **`Home`** tab pe click karein
2. **`Manage relationships`** button pe click karein
3. Ek dialog khulega jismein relationships ki list hogi
4. **Agar list mein kuch bhi hai:**
   - Har row ke baayein checkbox pe click karke **sab select** karein
   - **`Delete`** button click karein
   - Confirm karein
5. **Agar list khaali hai** — behtareen, kuch nahi karna
6. Dialog abhi **khula rehne dein** (agla step isi mein hai)

---

## STEP 3 — Gyarah relationships banayein

Har relationship ke liye **wahi 6 clicks** hain. Pehle `fact_trip` ki aath
(neeche), phir `fact_trip_daily_agg` ki teen (STEP 3b).

### Har relationship banane ka tareeqa

1. **`Manage relationships`** dialog mein **`New`** button click karein
2. Ek naya dialog khulega jismein **do table dropdowns** hain
3. **Upar wale dropdown** se pehli table chunein
4. Us table ke preview mein **column ke naam pe click** karein (column highlight ho jayega)
5. **Neeche wale dropdown** se doosri table chunein
6. Us table ke preview mein bhi **column ke naam pe click** karein
7. Neeche settings check karein:
   - **Cardinality**: `Many to one (*:1)`
   - **Cross filter direction**: `Single`
   - **Make this relationship active**: ✔ (tick) — *sirf #4 mein ise UNTICK karna hai*
8. **`OK`** click karein

### Aath relationships ki list

| # | Table 1 (fact) | Column | Table 2 (dimension) | Column | Active? |
|---|---|---|---|---|---|
| 1 | `fact_trip` | `date_sk` | `dim_date` | `date_sk` | ✔ tick |
| 2 | `fact_trip` | `time_sk` | `dim_time` | `time_sk` | ✔ tick |
| 3 | `fact_trip` | `pickup_zone_sk` | `dim_zone` | `zone_sk` | ✔ tick |
| 4 | `fact_trip` | `dropoff_zone_sk` | `dim_zone` | `zone_sk` | ✘ **UNTICK** |
| 5 | `fact_trip` | `vendor_sk` | `dim_vendor` | `vendor_sk` | ✔ tick |
| 6 | `fact_trip` | `payment_sk` | `dim_payment` | `payment_sk` | ✔ tick |
| 7 | `fact_trip` | `ratecode_sk` | `dim_ratecode` | `ratecode_sk` | ✔ tick |
| 8 | `fact_trip` | `weather_band_sk` | `dim_weather_band` | `weather_band_sk` | ✔ tick |

> ### #4 pe rukein — yeh sab se ahem hai
>
> `dim_zone` do dafa juri hai: ek dafa **pickup** ke liye, ek dafa **dropoff** ke
> liye. Power BI ek waqt mein **sirf ek** ko active rakhne deta hai.
>
> Jab aap #4 banayenge, Power BI shayad khud hi "Make this relationship active"
> ka tick hata de aur ek message dikhaye. **Yeh sahi hai — ghabrayein nahi.**
> Agar tick laga hua hai to **khud hata dein**.
>
> Yeh ADR-011 ka faisla hai: pickup active hai kyunki 90% analysis pickup pe hoti
> hai. Dropoff ke liye `Revenue by Dropoff Zone` jaise measures `USERELATIONSHIP`
> se us relationship ko temporary activate karte hain.

9. Aath ke aath ban jayein to **abhi `Close` na karein** — teen aur baaqi hain

---

## STEP 3b — `fact_trip_daily_agg` ki teen relationships

`fact_trip_daily_agg` bhi ek **fact table** hai, bas alag grain pe: ek row per
din × pickup zone × ratecode (71,781 rows, detail se 133 guna chhoti).

Isay bhi apni dimensions se jorna hai, warna woh model mein akela khara rahega
aur reviewer ko lagega ke bhool gaye.

| # | Table 1 (fact) | Column | Table 2 (dimension) | Column | Active? |
|---|---|---|---|---|---|
| 9 | `fact_trip_daily_agg` | `date_sk` | `dim_date` | `date_sk` | ✔ tick |
| 10 | `fact_trip_daily_agg` | `pickup_zone_sk` | `dim_zone` | `zone_sk` | ✔ tick |
| 11 | `fact_trip_daily_agg` | `ratecode_sk` | `dim_ratecode` | `ratecode_sk` | ✔ tick |

Wahi tareeqa: `New` → dono tables aur columns chunein → Cardinality
`Many to one (*:1)` → Cross filter `Single` → active tick → `OK`.

Ab **`Close`** click karein. Kul **11 relationships** honi chahiyein.

> ### Yeh do fact tables ek saath kyun?
>
> Yeh Kimball ka standard pattern hai: **do facts, alag grain, ek hi conformed
> dimensions.** `dim_date` aur `dim_zone` dono ko filter karti hain, aur har fact
> apne grain pe sahi jawab deta hai.
>
> **Imaandaar baat:** abhi is aggregate ka koi measure nahi hai, aur Import mode
> mein 9.5M rows waise hi tez hain — to yeh abhi kuch kama nahi raha. Iski asli
> jagah **Phase 6c** hai, Direct Lake ke saath, jahan scan ka size seedha cost
> banta hai. Abhi isay sahi tareeqe se jorna is liye zaroori hai ke pattern
> mukammal aur durust rahe.

---

## STEP 3c — Aggregate ke columns chhupa dein

Taake koi ghalti se `fact_trip` aur `fact_trip_daily_agg` ke numbers ek hi
visual mein mila na de.

1. Right panel mein **`fact_trip_daily_agg`** ko expand karein
2. Har **numeric column** pe right-click → **`Hide in report view`**

   Yeh chhupane hain: `trip_count`, `passenger_count`, `total_distance`,
   `total_duration_min`, `fare_amount`, `tip_amount`, `tolls_amount`,
   `congestion_surcharge`, `airport_fee`, `total_amount`, `billable_trips`,
   `card_trips`, `card_tip_amount`, `card_fare_amount`, `dq_flag_count`

3. `date_sk`, `pickup_zone_sk`, `ratecode_sk` bhi chhupa dein (woh keys hain)

> Poori table chhupti nahi — relationships kaam karti rahengi. Bas koi ghalti se
> `trip_count` ko `Trips` samajh kar visual pe nahi daal sakega. **Ek fact ka
> number doosre fact ke number ke saath jorna sab se aam modelling ghalti hai.**

---

## STEP 4 — `security_borough` ko akela chhorein

> **Iski koi relationship nahi banani.** Bilkul koi nahi.

Yeh table RLS ke liye hai. Role ka expression isay **parhta** hai, lekin yeh
model se **juri nahi** hoti. Agar aap ise `dim_zone` se jorr denge to RLS kaam
karna band kar dega.

Model view mein `security_borough` ka box **alag thalag** khara hona chahiye,
koi line uss se nikal kar kisi aur table tak nahi jani chahiye.

---

## STEP 5 — Relationships check karein (nazron se)

Model view mein dekhein:

- `fact_trip` se **8 lines** nikal rahi hongi
- `fact_trip_daily_agg` se **3 lines** nikal rahi hongi
- `dim_zone` tak kul **teen lines** jayengi:
  - `fact_trip` se **solid** line ← pickup, active
  - `fact_trip` se **dotted (nuqton wali)** line ← dropoff, inactive
  - `fact_trip_daily_agg` se **solid** line
- `dim_date` aur `dim_ratecode` tak **do-do lines** (ek har fact se)
- `security_borough` se **koi line nahi**
- **Koi table akeli khari nahi honi chahiye** (siwaye `security_borough` ke)

> **Agar dono lines solid hain**, to #4 abhi bhi active hai. Us line pe
> **double-click** karein aur "Make this relationship active" ka tick hata dein.

---

## STEP 6 — `dim_date` ko date table mark karein

> **Yeh step skip kiya to time intelligence ke saare measures blank aayenge.**

### Pehle check: `dim_date` mein kitni rows hain?

Right panel mein `dim_date` pe click karke Table view mein dekhein.

| Rows | Matlab |
|---|---|
| **366** | ✅ Theek hai, aagey barhein |
| **367** | ❌ Rukein — neeche wala fix karein |

<details>
<summary><b>Agar 367 rows hain — yeh karein</b></summary>

Aapki `dim_date` query mein unknown member (`date_sk = -1`) abhi mojood hai.
Uska `date` NULL hai, aur Power BI date table mein NULL qubool nahi karta —
error aayega: *"The date column can't have nulls."*

1. `Home` → **`Transform data`** (Power Query Editor khulega)
2. Baayein panel mein **`dim_date`** pe click karein
3. `Home` → **`Advanced Editor`**
4. Sab select (Ctrl+A), delete, aur yeh paste karein:

```m
let
    Source   = Parquet.Document ( File.Contents ( RepoRoot & "\exports\dim_date.parquet" ) ),
    Calendar = Table.SelectRows ( Source, each [date_sk] <> -1 )
in
    Calendar
```

5. **`Done`** → **`Close & Apply`**
6. Ab `dim_date` mein 366 rows hongi

</details>

### Ab mark karein

1. Right panel (**Data** pane) mein **`dim_date`** table dhoondein
2. Uske naam pe **right-click** karein
3. **`Mark as date table`** chunein → phir **`Mark as date table`**
4. Ek dialog khulega — **`Mark as a date table`** toggle ko **On** karein
5. **`Choose a date column`** dropdown se **`date`** chunein
   *(`date_sk` nahi — woh ek number hai. `date` asli tareekh hai)*
6. Koi laal error message **nahi** aana chahiye
7. **`Save`** click karein

### Yeh row kyun hatai — 30 second ka jawab

Warehouse (`dim_date` mein 367 rows) mein unknown member **zaroori** hai: 18 trips
ki tareekh 2002/2008/2009 hai (vendor clock errors), aur unka FK kahin resolve
hona chahiye warna inner join unhein chup chaap gira dega — yeh ADR-005 hai.

Lekin Power BI ka date table teen shartein maangta hai: date type, **no nulls**,
contiguous. Unknown member ka `date` NULL hai — to woh model mein nahi ja sakta.

**Dono sahi hain, aur takraa rahe hain.** Hal: warehouse row rakhta hai, semantic
model usay filter kar deta hai, aur woh 18 rows Power BI ki apni **blank row** pe
chali jati hain. Trips ka total **9,546,890 hi rehta hai** — kuch nahi khota.

Poori tafseel: `docs/adr/adr-012.md`

---

## STEP 7 — Sab kuch sahi hai? Ek quick test

Ab ek chhota test karke dekhte hain ke relationships theek hain.

1. **Report view** pe jayein (baayein taraf pehla icon)
2. Right panel se **`dim_zone`** ko expand karein → **`borough`** pe tick lagayein
3. Canvas pe ek table visual ban jayega jismein 8 boroughs honge
4. Ab **`fact_trip`** ko expand karein → **`total_amount`** pe tick lagayein
5. Table mein har borough ke saamne ek number aa jayega

**Expected result — 8 rows, exact numbers:**

| borough | total_amount |
|---|---:|
| Manhattan | 193,813,130.49 |
| Queens | 57,202,400.13 |
| Brooklyn | 3,117,925.16 |
| Unknown | 875,073.34 |
| Bronx | 864,845.67 |
| N/A | 462,577.75 |
| EWR | 93,213.07 |
| Staten Island | 11,954.72 |
| **Total** | **256,441,120.33** |

> ✅ **Agar Manhattan 193,813,130.49 dikha raha hai — relationships theek hain.**
>
> Total `256,441,120.33` hona chahiye — yeh wahi number hai jo
> `docs/measure-targets.md` mein `Total Revenue` ka target hai. Matlab Power BI
> ka jawab DuckDB ke jawab se **penny tak** mil raha hai.
>
> ❌ **Agar har borough ke saamne wahi number hai** (256,441,120) — to
> `pickup_zone_sk → dim_zone` wali relationship nahi bani. STEP 3 ka #3 dobara karein.
>
> ❌ **Agar sab blank hain** — column ghalat chuna hai. Relationship pe
> double-click karke check karein.

6. Test ho jaye to woh visual **delete** kar dein (select karke Delete key)

---

## STEP 8 — Save karein

**Ctrl + S** dabayein.

---

## ✅ Ab kya hua

- 10 tables load hain
- **11 relationships** bane (8 detail fact se, 3 aggregate fact se), jismein
  1 jaan-boojh kar **inactive** hai
- Aggregate ke columns chhupe hue hain
- `dim_date` date table mark hai (366 rows)
- Model ka dhaancha mukammal hai

**Abhi measures nahi bane** — woh agla step hai (`STEP-BY-STEP-3.md`), jismein
ek script se 46 measures ek saath ban jayenge.

---

## Agar kuch ghalat ho jaye

| Masla | Hal |
|---|---|
| Relationship dialog mein column nazar nahi aa raha | Us table ke preview ko **daayein scroll** karein — columns bohot hain |
| "You can't create a relationship because one already exists" | Woh relationship pehle se hai. `Manage relationships` mein dekhein |
| Dono `dim_zone` lines solid hain | #4 pe double-click → "Make this relationship active" ka tick hatayein |
| `Mark as date table` grey/disabled hai | `dim_date` table select nahi hui. Right panel mein table ke **naam** pe right-click karein |
| Date table validation fail | `date` column chuna hai ya `date_sk`? `date` hona chahiye |
| Har borough ke saamne same number | pickup relationship missing hai — STEP 3 #3 |
| Numbers thora alag hain (~193,813,100 vs 193,813,131) | Bilkul theek — maine rounded figures diye hain |
