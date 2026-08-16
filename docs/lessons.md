# Lessons

Things that went wrong, what they cost, and what changed as a result.
Kept because debugging judgement is the part of this work that transfers.

---

## Phase 0 — Foundation

**One browser profile, one identity.** Roughly 45 minutes were lost to an
`AADSTS16000` authentication loop: the Entra portal kept resolving sign-in
against the wrong tenant context because several Microsoft accounts shared
one browser profile. Every authentication failure in this phase traced back
to that. A dedicated browser profile should have been the first action taken,
not the fourth.

**Free is not the same as permitted.** Two Fabric environments were
immediately available, both belonging to clients. Using either would have
consumed client capacity, written to their audit logs under a shared service
account, and in one case burned a one-time trial capacity the client may
later need. The cost of building an independent tenant was zero dollars and
about an hour. Convenience is not authorisation.

**Rule out dead ends early.** The Microsoft 365 Developer Program was the
obvious route to a free tenant and no longer qualifies without a Visual
Studio subscription. Checking that first saved pursuing it.

**Shells are not interchangeable.** Directory-creation commands failed
because `cmd` syntax was run in PowerShell. The VS Code integrated terminal
is PowerShell by default. `git` behaves identically in both, which makes the
difference easy to forget.

**Read the release page, not the version number.** Python 3.12.13 is the
latest 3.12 patch and ships no Windows installer — it is source-only.
3.12.10 is the last release with binaries.

---

## Phase 1 — Bronze profiling

**Rate, not count.** The first zone breakdown ranked by raw count and
returned the busiest Manhattan zones — a volume ranking wearing a
quality-analysis costume. Ranking by percentage revealed a 40x spread across
zones, which is the actual finding. Count answers "where is the volume".
Only rate answers "where is the problem".

**Means lie on skewed data.** Mean trip distance of 11.69 mi versus 3.39 mi
suggested the null block was long airport runs. Percentiles showed the
opposite: shorter at p90 and p99, with the mean dragged up by rows recording
312,722 miles. The capped mean was 2.85 versus 3.39 for normal rows — the
null-block trips are *shorter*, not longer. The outliers had reversed the
direction of the finding, not merely exaggerated it.

**122 rows out of 9,554,778.** That is 0.0013% of the dataset, and it was
enough to distort the mean 4.1x and send three hypotheses in the wrong
direction. Check the distribution before building a rule on the average.

**Test the hypothesis before writing the rule.** Vendor-specific and
airport-related explanations were both plausible and both wrong. Had either
been accepted, the Silver layer would now encode a false assumption — and it
would have looked correct, because the rule would have been consistent with
the (misleading) mean that produced it.

**Geography can falsify a hypothesis outright.** Several dropoff zones showed
a 24-mile average inside an island 13 miles long. That is not a weak signal
or a matter of interpretation; it is impossible, and it killed the airport
hypothesis faster than any statistical test would have.

**Filenames are not partitions.** The March file contains April rows and rows
dated 2002, 2008 and 2009. Partitioning by source filename would have routed
data into the wrong period silently — the kind of error that surfaces months
later as an unexplained variance in a finance report.

**Save before running.** Twenty minutes were spent debugging a script that
had not been written to disk. The old version ran perfectly.

**Idempotence is cheap if built in first.** Adding an existence check to the
download script took one line and made every subsequent re-run safe. Adding
it after a partial download would have meant reasoning about which files were
complete.

---

## Phase 2 — Silver

**Flag the source, not the cleaned column.** Flags were first computed after
mapping `passenger_count` 0 to NULL, so `NULL_BLOCK` absorbed the
`ZERO_PASSENGERS` rows and read ~857k instead of ~751k. Fixed by preserving a raw
passenger column. There is now a test asserting the two flags never co-occur,
because the failure looked exactly like a real finding.

**A business key must include the columns that make two rows different.** A key
over the non-money columns alone collapses ~101.6k refund pairs — a +N charge and
its −N reversal — into single rows, deleting one side of a real financial event.
For financial data the signed amount is part of the identity.

**Quarantine is a routing decision, not a value judgement.** Three rules are
physically impossible and cannot be repaired by any cleaning logic; everything
else is flagged and kept. Getting that boundary right once means no later
argument about whether a negative fare is "bad data" — it is a refund.

---

## Phase 3 — Gold

**An SCD2 initial load opens at beginning-of-time, not at the start of the data.**
`valid_from = 2024-01-01` looked obviously correct and quietly sent 18
broken-clock trips to the unknown zone member: their pickup dates fell off the
front of every validity window. `1900-01-01` fixed it. The as-of join is only as
good as the earliest window you gave it.

**Unknown members exist for the rows you have not thought about.** 18 trips dated
2002–2009 were dropped by an inner join to `dim_date` and the loss was invisible
until an invariant counted rows. The fix is one row per dimension and a LEFT
join; the cost of not having it is a number that is quietly wrong forever.

**Money conservation is the invariant that earns its keep.** After eight joins
including two SCD2 as-of joins, every fare component still totals exactly what
Silver had. Row counts catch dropped rows; only money conservation catches a join
that fans out *and* one that drops, at the same time, in offsetting amounts.

**A model that builds is not a model that works.** The real test was answering
four business questions with plain star joins — no CASE statements, no subqueries
against Silver, no hard-coded codes. Two of the four were impossible in the
original four-dimension star, and nothing in that build reported a problem.

---

## Phase 2–3 rebuild — 2026-08-15

**Twelve passing invariants on a table missing five columns is still a green
build.** The original Silver dropped the entire middle of the fare waterfall at
the typing step. Every invariant passed, because an invariant proves the data you
*kept* is self-consistent — it says nothing about the data you did not keep. The
only defence is profiling every column before deciding which ones matter.

**Assert the failure mode, not the happy path.** "The three files have identical
schemas" was true and useless. Testing what happens when they *stop* matching
found that DuckDB silently discards a column a later file adds — no error, no
warning, no row-count change. The TLC adds `cbd_congestion_fee` in 2025. That is
a data loss that would have shipped.

**Do not trust a `timezone=` parameter until it has passed a DST check.**
Open-Meteo's archive applies one fixed UTC offset to a whole request range
instead of switching at the boundary. Asking it for New York local time would
have labelled two thirds of the window one hour late — invisibly, because every
total still adds up. Fetch UTC, convert against the IANA database, and verify at
the one hour where local time is provably irregular.

**One extra `GROUP BY` reversed a finding — again.** Uncontrolled, rainy hours
had the highest trips per hour. Holding daypart constant, adverse hours are
quieter in every daypart, because rain lands in hours that were already busy.
This is the same failure as the Phase 1 distance-mean error wearing different
clothes: an aggregate computed over a confounded population is not evidence.

**Write the correction next to the original number.** Three figures in
`docs/data-quality.md` were wrong (refund pairs) or reversed
(store-and-forward). Striking them through and stating the corrected value is
more useful than a clean document, because the next reader learns the failure
mode as well as the fact.

**Docs drift silently and fast.** Between the Phase 3 commit and this rebuild,
`gold-spec.md` described a four-dimension star that no longer existed,
`silver-spec.md` listed 7 of 11 flags, and the traceability matrix still said
"end of Phase 2" despite a commit titled "Close Phase 3". Nothing failed. A spec
that describes a model you no longer have is worse than no spec — it is
confidently wrong, and it is the artefact a reviewer reads first.