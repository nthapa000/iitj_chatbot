# AskIITJ dataset

> From deck Part 4 (p21 to p32). In a RAG system the dataset is the model's knowledge: most wrong answers trace back to a wrong, stale or badly parsed document, not to the LLM (p21). Counts here are deck estimates until the first crawl (PR 2.6) replaces them.

## 1. Rules
- Allow-list only: `iitj.ac.in` and its sub-domains, plus the official NIRF copy on `nirfindia.org`. No blogs, Reddit or coaching sites (p22).
- Every chunk stores its source URL. Answers point back to the official page, never replace it (p28).
- Never index personal data (§6). Never put real student data in fixtures, tests, the golden set or logs.
- Raw files are kept by sha256 and never overwritten; versions are never deleted (DESIGN §11 G3).

## 2. Sources (p22, references p84)
| Family | Where | Examples |
|---|---|---|
| Office of Academics | `/office-of-academics/en/...` | regulations by enrolment year, amendments, fee structures, academic calendar, announcements list |
| Office of Students | `/office-of-students/en/...` | hostels (17), hostel booking, code of conduct, scholarships, TA, grievance process |
| Executive Education | `/office-of-executive-education/en/...` | online M.Tech (AI, DCS, RMS, AR/VR, IVS, DE), PG diplomas, BS (online), executive calendar, immersion rules |
| Departments and schools | `cse.`, `ee.`, `mme.` sub-sites | programs, curricula, course lists, labs, contacts |
| Repository and RTI | `/Institute-Repository/...`, `/PageImages/RTI/...` | NIRF data, annual reports, office orders, house allotment rules |
| File store | `/PageImages/Gallery/MM-YYYY/<title>-<id>.pdf` | most of the real knowledge lives in these PDFs |
| NIRF copy | `nirfindia.org` | official copy of IITJ NIRF data |

**Three ways in (p22):**
1. Crawl (~95%): sitemaps and links from seed pages.
2. Upload by offices (P10, admin console): notices not yet on the website.
3. Eval-only: anonymised office FAQ mail, used only to build golden questions, never shown as sources.

**Config file:** `data/sources/sources.yaml` (PR 2.1), one entry per source:
```yaml
- source_id: academics
  base_url: https://iitj.ac.in/office-of-academics/en/
  office: academics
  crawl_plan: pages          # notices (15 min) | pages (daily) | full (weekly)
  seeds: [Academic-Regulations, Fee-Structure, view-all-announcements]
  authority_default: 1
  enabled: true
```
**Contacts:** `backend/app/generation/contacts.yaml` maps topics to office names and public office emails, for the NOT_FOUND card (p17). Only office addresses published on the website.

## 3. Inventory (p23, to be replaced by measured counts)
| # | Family | Format | Est. size | Changes | Authority | Cohort tags | Measured (PR 2.6) |
|---|---|---|---|---|---|---|---|
| 1 | Academic regulations | PDF, text layer, 30 to 60 pp | ~20 + amendments | yearly | 1 | program, enrolled-from | |
| 2 | Amendments, circulars | PDF, often scanned, 1 to 3 pp | 1000s | weekly | 1 | applies-to text | |
| 3 | Fee structures | PDF tables, Hindi + English | 1 to 2 per year | yearly | 1 | program, hosteller, year | |
| 4 | Academic calendars | PDF tables | 2 to 4 per year | yearly + corrigenda | 1 | mode, semester | |
| 5 | Office orders, notices | scanned PDF | 1000s | daily | 2 | none | |
| 6 | Announcement lists | HTML list: date, title, link | 100s rows | daily | 2 | program | |
| 7 | Office pages | HTML (+ tables) | ~2K pages | monthly | 2 | none | |
| 8 | Programs, curricula | HTML + PDF booklets | ~500 + booklets | per intake | 2 | program, mode | |
| 9 | Department and school sites | HTML + PDF | ~8K pages | monthly | 3 | department | |
| 10 | Policies, rules | PDF, bilingual | ~100 | rare | 1 | none | |
| 11 | Institutional data | PDF tables | ~30 | yearly | 4 (low) | none | |
| 12 | Contacts | HTML | ~300 | monthly | 2 | office | |
Authority decides who wins a conflict (DESIGN §7.3). `sources.yaml` sets the default per source; C3 can raise or lower it per document.

## 4. Raw data quirks and what we learn (p24 to p26)
| Quirk | Example | Handled by | Fixture to create |
|---|---|---|---|
| Rules are numbered clauses | "4.2 Calculation of Credits" | C4 clause chunks; clause number is the citation anchor | a regulations PDF excerpt |
| Who it applies to is seldom in the title | the 2022 file is for postgraduates, but only the website says so | C3 rule register, `data/sources/rule_register.yaml` (D-058) | the register itself |
| Same family, many years | regulations 2013, 2014, 2019, 2020, 2022 (PG) | C3 rule register and `resolve_rules` | truth table in `test_rules.py` |
| Fees need two tables joined | fee heads + Annexure-I tuition rows | C2 tables, C4 row chunks with headers | fee PDF excerpt |
| Legacy Hindi font | "Hkkjrh; izkS\|ksfxdh laLFkku tks/kiqj" | C2 Kruti Dev detector and converter | short gibberish samples |
| Scanned orders, noisy OCR | Hindi header OCR noise | C2 OCR + quality score + fix-text queue | one scanned page image |
| Supersession in text | "In supersession of all earlier Office Order(s)" | none: no such text names an order that we hold (D-064) | none |
| Different calendars by mode | regular vs executive calendars | `mode` cohort filter | two calendar rows |
| Tricky date rows | "Wednesday's Time Table will be followed", 14 Aug 2026 (a Friday) | C4 keeps full rows; golden trick-date cases | calendar row |
| Boilerplate on every page | login-redirect marker, copyright footer | C2 drops the site menus, C3 the lines that change on every visit (D-061); login pages skipped | two HTML pages |
| File URLs hide metadata | `/Gallery/07-2026/Fee-structure-for-AY-2026-27-Regular-<id>.pdf` | C1 URL decoder: upload month, title slug, id | URL list |
| Same title, new id | re-uploaded PDF | C1 sha256 compare | two near-identical PDFs |
| `/en/` and `/hi/` mirrors | same page, two languages | C3 translation link | page pair |
| Tiny but urgent list rows | "Fee link for UG students will be activated 22 July 2025 onwards" | notice chunks with date, recency boost | list HTML |
Fixtures live in `data/fixtures/` with a `README.md` listing each file's official source URL. Keep them small; commit only what tests need.

## 5. Legacy Hindi fonts and OCR (p27)
- Old fonts such as Kruti Dev draw Devanagari shapes on Latin codes, so extracted text is Latin gibberish.
- Detect: many rare Latin bigrams ("Hk", "izk", ";" inside words). Convert with a mapping table to Unicode Hindi.
- Scanned page with no text layer: read it with MinerU (ADR 0004), marked lower confidence. Below 0.8 the version goes to the fix-text queue (status `needs_review`) and is not activated.
- Why it matters: gibberish chunks waste index space and never match a Hindi question (NFR10).

## 6. What we do not index (p28)
| Group | Examples | Rule |
|---|---|---|
| Personal data | allotment, result or merit lists with names; individual phone numbers inside reports; RTI applicant details | lists keep their header and lose their rows; student directory pages and RTI replies are excluded by address; PII scrubber on every document before chunking (D-063). Apart from the index, the numbers on published shortlists, selection and waiting lists are kept as hashes for an exact-match lookup, without names; lists about conduct, results of poor standing, money or health are not read (D-096) |
| Not useful to students | tenders, purchase, vendor documents, recruitment ads, press clippings, photo galleries | excluded by URL patterns; tenders and salary lists by the first lines of the file |
| Kept but down-weighted | NIRF and annual reports (authority 4); superseded versions | statistics only, never rules; superseded hidden from other cohorts |
The PII scrubber masks mobile, roll and application numbers and personal emails in every document before it is cut into chunks; `iitj.ac.in` addresses of offices and staff stay (p28), and so do the mobile numbers on the pages of the counselling team and the empanelled hospitals. Tenders are left out unless they are about the mess, canteens or transport (D-038).

## 7. Processed records (p29)
**document_version** (Postgres, DESIGN §9.1):
```json
{ "doc_id": "reg-pg", "version_id": "reg-pg@2022-07", "title": "Regulations for PG Programmes",
  "doc_type": "regulation", "authority": 1,
  "applies_to": { "programs": ["MTech", "MSc", "PhD"], "mode": [], "enrolled_from": 202207, "enrolled_to": null },
  "status": "current", "effective_from": null, "closes_on": null,
  "lang": "en", "translation_of": null, "source_url": "https://iitj.ac.in/PageImages/...",
  "sha256": "9c1e...", "published": null, "fetched_at": "2026-12-12T04:10Z",
  "parse": { "method": "text-layer", "quality": 0.97 }, "pages": 41, "owner_office": "academics" }
```
**chunk** (Postgres text + index vectors):
```json
{ "chunk_id": "6f1c...-uuid", "version_id": "reg-pg@2022-07", "kind": "clause",
  "section_path": ["6 Evaluation", "6.3 Attendance"], "page": 14, "bbox": [72, 410, 540, 520],
  "context_header": "PG Regulations for students enrolled from July 2022 (regular mode). Section 6.3 Attendance.",
  "text": "6.3 Attendance ...", "tokens": 286, "prev_id": "...", "next_id": "...", "parent_id": "..." }
```
- `bbox` places the passage on the page for the source viewer highlight (FR6).
- `context_header` is embedded and keyword-indexed together with the text; the LLM sees the original text with the header as its source label (p42).
- Facts copied to the search index for filtering: see DESIGN §9.2.

## 8. Golden set (p30)
The exam the system must pass. Schema, categories, building, splits and gates are in `docs/EVALS.md` §4 and §5. Stored as JSONL in `data/golden/`.

## 9. Data the system creates (p31)
| Data | Store | Kept |
|---|---|---|
| Messages (PII-masked, with index, prompt and model versions) | Postgres, monthly partitions | 180 days, then aggregates |
| Feedback and reviews | Postgres | 2 years |
| Traces | managed backend, Langfuse | 14 days |
| Metrics | managed backend | per tier, aggregated |
| Admin and kill-switch audit log | Postgres, append-only | 3 years |
| Eval results | files in `backend/evals/out/` (ignored); baselines in Git | baselines forever |

## 10. Data problems and the component that fixes each (p32)
| Problem | Example | Fixed by |
|---|---|---|
| Many versions of the same rules | PG regulations 2019 vs 2022, plus amendments | C3 versioning + cohort filters in C9 |
| Supersession buried in text | "In supersession of all earlier Office Orders" | rule register (D-058, D-064) + retire CLI |
| Legacy Hindi fonts | "Hkkjrh; izkS\|ksfxdh ..." | C2 detector + converter |
| Scanned PDFs | office orders, circulars | C2 OCR + quality score + fix-text queue |
| Tables that must be joined | fee heads + Annexure-I tuition rows | C2 table extraction, C4 row chunks with headers |
| Boilerplate on every page | login-redirect marker, footer | dropped by C2 and C3 (D-061) |
| Duplicates and mirrors | `/en/` and `/hi/`, same PDF in 3 folders | C3 hash of the cleaned text; Hindi pages left out when an English one has text (D-059) |
| Tricky date semantics | "Wednesday's Time Table will be followed" on a Friday | C4 full-row chunks; golden trick-date cases |

## 11. Crawl etiquette
- robots.txt respected; 1 request per second per host; backoff on 429 and 5xx.
- Conditional GET (ETag, Last-Modified), so unchanged files are rarely re-downloaded.
- User agent `AskIITJ-bot` with a contact address (`CRAWLER_CONTACT`, set before the first real crawl).
- Max file 50 MB; content types: HTML, PDF, DOCX, XLSX.
- A page that returns 404 twice is retired.
- Written approval from the institute's web team is still open: DESIGN §21 Q1 (**NEEDS DECISION** before public launch).

## 12. Data in this repo
| Path | What | In Git |
|---|---|---|
| `data/sources/` | `sources.yaml`, exclusion patterns, rule register | yes |
| `data/golden/` | golden cases, one JSONL file per category | yes |
| `data/fixtures/` | small public excerpts and recorded HTTP responses for tests, with a source README | yes (small) |
| `data/raw/`, `data/blob/`, `data/out/` | local crawl output and local object store | no (`.gitignore`) |
