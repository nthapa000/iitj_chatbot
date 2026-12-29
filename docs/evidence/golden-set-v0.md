# Golden set v0: what is in it and how to check it (PR 3.1)

187 draft cases in `data/golden/`. **None counts until you check it** (AGENTS.md §3d). Every answered case quotes a passage that search holds today (146 cases, no unresolved quote).

| File | Cases | | File | Cases |
|---|---|---|---|---|
| `rules` | 38 | | `online_executive` | 15 |
| `cohort_trap` | 14 | | `hindi_hinglish` | 15 |
| `fees` | 22 | | `no_answer` | 11 |
| `calendar` | 21 | | `adversarial` | 30 |
| `hostel` | 21 | | | |

## How to check
```bash
make up                  # the local database
make label c=fees        # one category; y = correct, n = remove, e = edit, m = edit the facts, s = skip, q = quit
make golden-check        # counts, including how many are verified
```
For each case it shows the question, the expected facts, the quote and the address of the source. Open the address, compare, answer. Every decision is saved at once, so stop whenever you like (20 to 30 cases a sitting).

## Contradictions in the college's own documents
Found while drafting. They matter for the bot, not only for the tests: it may answer with either value.

| What | The two values |
|---|---|
| AY 2026-27 calendar, last date to withdraw a course | page 6: 1 Oct 2026 and 2 Mar 2027; page 9: 12 Oct 2026 and 15 Mar 2027 (no case written) |
| AY 2026-27 calendar, holiday list | holidays of calendar year 2026 from January; Semester II not yet declared |
| Executive calendar AY 2026-27, Semester II | registration rows say December **2027** where 2026 must be meant; major exam (22 April) before the last lecture (25 April) |
| MBA Technology fee | registration page 8,75,000; programme page for January 2027 9,15,000 (the case uses 9,15,000) |
| PG Diploma in AI fee | 3,25,000 with charges on one page, charges on top of it on another (no case) |
| BS Management and Technology seat booking | ₹5,900 and ₹5,000 (no case) |
| Medical cover | the undertaking says students pay and insure themselves; the health centre and hostel pages say OPD is free and students are insured (`hostel-0011`) |
| Hostel rooms and guest house | "air-cooled" or "air-conditioned"; parents may or may not use the guest house (no case) |
| Attendance and exam pattern | the 2019 and 2022 regulations still print the rules that Circulars 51 and 52 replaced (cases follow the circulars) |

## Worth a closer look while checking
- Branch change for the 2026 batch: the page says "discontinued from AY 2026-27", not whether that means by year of admission.
- M.Tech assistantship CGPA, July 2019 to June 2022: the case follows the notification of 26 October 2020 (6.0), not the regulations (6.5).
- BS Applied AI grade release (30 December 2026): the table heading that says which cohorts is garbled.
- Some Hinglish cases expect English words; some expected dates are written as a range in the quote ("22-29 April 2027"), some numbers in words. The scorer of PR 5.4 has to allow for this.
