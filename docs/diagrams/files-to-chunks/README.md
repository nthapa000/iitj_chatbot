# From files to chunks: architecture in pictures

> How a saved web page or PDF becomes small, labelled, citable chunks that search can find, and what happens to DOCX and XLSX files.
> Made with `/architecture-diagram` on 2026-12-19 from `docs/ARCHITECTURE.md` §3, `docs/DESIGN.md` §4, §5, §7, §9, §12, §13, `docs/DATASET.md` §4 to §7, `docs/PLAN.md` PR 2.3 to 2.6, `docs/STATUS.md` D-037 and D-038, and `backend/ingestion/`. Status: **partly built**. The crawler saves raw files and queues a parse job (PR 2.2). Parsing, cleaning, chunking and indexing are designed but not built yet (PR 2.3 to 2.6).

## In one minute
- The crawler saves every changed file once, named by its fingerprint (sha256). Then it queues a **parse job**.
- Each format gets its own parser: HTML through a main-text extractor, and PDF through PyMuPDF or, for scans, a layout OCR model. Both produce the **same document tree** of headings, paragraphs, lists and tables, each block with its page and position box.
- A parsed file is **checked before it is trusted**. The numbers must agree between readers and the quality must be 0.8 or more. A file that fails waits in "needs review" and is never indexed.
- The trusted tree is then **cleaned and labelled** (C3). Boilerplate and duplicates are removed, then labels are added: what kind of document it is, who it applies to, which older version it replaces.
- Finally it is **cut along its own seams** (C4) into clause, table-row and notice chunks. Each chunk gets a **context header** (C5), is saved in Postgres and becomes vectors in Qdrant (C6).
- **DOCX and XLSX** are downloaded and stored today, but no parser for them is in the plan yet (see "Open question" below).

## How to read the pictures
- Read left to right, top to bottom. Arrows show what moves where; the words on an arrow say what moves.
- Colour shows the kind of part; each picture has a key at the bottom.
- A dashed border means planned, not built yet. A dashed arrow means it happens in the background or later.
- Pictures 3 to 7 hold no built parts at all, so their subtitle says "Design, not built yet" instead of dashing every box.

## 1. From any saved file to search-ready chunks
![The whole path: raw files, a split by file type into the HTML and PDF parsers, one document tree, then clean, chunk, context header, embed and the two stores](01-files-to-chunks-big-picture.jpg)

- **Raw files** are built. The crawler (C1) keeps four content types: `html`, `pdf`, `docx`, `xlsx` (`EXTENSIONS` in `backend/ingestion/crawler/change.py`). Each changed file gets a new `document_version` and a `parse` job in the Postgres queue.
- **Which file type?** sends HTML and PDF to their own parsers. DOCX and XLSX stop there: nothing in DESIGN or PLAN parses them yet.
- Both parsers write one **Document tree**. This is the central idea: every later stage reads only the tree, so adding a new format means writing one new parser and nothing else.
- After the tree: **Clean and label (C3)**, **Chunker (C4)**, **Context header (C5)**, **Embed and index (C6)**, then **Postgres and Qdrant**.
- Every stage is a job keyed by sha256 or version id, so running a stage twice changes nothing (AGENTS.md §3 rule 6).
- More: [ARCHITECTURE §3 Components](../../ARCHITECTURE.md#3-components-and-where-they-live), [DESIGN §10 Flows (F1)](../../DESIGN.md#10-flows)

## 2. HTML pages: from a web page to a tree
![An HTML page goes through main-text extraction, structure reading and language marking to a document tree; tables become table blocks; the crawler separately follows links](02-html-pages.jpg)

- **Saved web page** comes from the object store. The crawler already skips login-redirect pages before saving (`crawler/pages.py`).
- **Find the main text**: `trafilatura` keeps the article and drops menus, header and footer. That is boilerplate inside *one* page; lines repeated across *many* pages are removed later in C3.
- **Read the structure**: `selectolax` or `beautifulsoup4` (DESIGN §5 allows either) maps `h1` to `h6` to headings with levels, `p` to paragraphs, `li` to lists, and `table` to **Table blocks** that keep header cells for every row.
- **Mark the language** of each block (`en`, `hi`, `hi-Latn`), because the site has `/en/` and `/hi/` mirrors and some mixed pages.
- **Crawler link finder** is built. Links inside a page (PDFs, other pages) join the crawl queue. A linked PDF becomes its own file and its own version; it is not pasted into the page.
- Pictures on pages are not captioned or OCR'd for now. Of about 3,860 images in the first crawl, sampled ones held no student-facing facts (D-037).
- More: [PLAN PR 2.3 (2.3.1)](../../PLAN.md#pr-23--parser--l), [DATASET §4 quirks](../../DATASET.md#4-raw-data-quirks-and-what-we-learn-p24-to-p26)

## 3. PDFs: two roads, one tree
![A PDF with a text layer is read by PyMuPDF, hidden text is stripped and tables found; a scanned PDF goes to bulk GPU OCR on the first run or to the MinerU API when new; OCR output is imported into the same document tree](03-pdf-two-roads.jpg)

- **Has a text layer?** In the first crawl, 96% of PDF pages had real text (152 of 160 PDFs). Only about 7 were image-only scans, but they are real student documents (attendance circulars, CGPA conversion).
- **Text road (most files):**
  - **PyMuPDF reads text**: bigger or bold fonts become headings; clause numbers such as "6.3" are kept as anchors for citations; every block keeps its page and box (`bbox`) so the source viewer can highlight it.
  - **Strip hidden text**: white or tiny text is removed at parse time, so a hidden instruction inside a PDF never reaches the model (AGENTS.md §3 rule 8).
  - **PyMuPDF finds tables** with `find_tables()`. Header rows are kept, and when a table runs onto the next page the header is carried with it, so a fee row still knows its column names.
- **Scan road:**
  - **First run or new?** All stored PDFs are OCR'd **once in bulk on the college GPU server** with an open-source layout model. After launch, **new and changed** PDFs go to the hosted **MinerU API**. Our stored bytes are uploaded, never the URL.
  - **Import OCR output**: MinerU's `content_list.json` (blocks, HTML tables, page, box) is turned into the same tree. The raw OCR output is stored once by fingerprint, model and version, so re-chunking never re-runs OCR.
  - If MinerU is down, over quota or the token has expired, the file waits in `needs_review` for the next GPU batch.
- Note: DESIGN §5 and ARCHITECTURE §3 still name Tesseract `hin+eng`. PLAN PR 2.3 (owner direction D-037) replaces it with layout OCR, **if** the ADR in 2.3.4 accepts it after a comparison on about 15 PDFs.
- More: [PLAN PR 2.3](../../PLAN.md#pr-23--parser--l), [DATASET §5 Hindi fonts and OCR](../../DATASET.md#5-legacy-hindi-fonts-and-ocr-p27)

## 4. Checks before a parsed file is trusted
![The tree is cross-checked for numbers and dates, scored for quality, and either sent to needs review or cleaned: legacy Hindi fonts fixed, text tidied, language marked, giving a trusted tree](04-checks-before-trust.jpg)

- **Compare numbers and dates**: where a PDF has both a text layer and OCR, the two readers must find the same numbers, dates and amounts. This is the strongest signal of a bad read (D-037).
- **Score parse quality** from the per-page signals: no text layer, garbled text, ragged tables (uneven columns, many empty cells, non-numbers in number columns), confusing layout.
- **Agree and 0.8+?** If not, the version goes to **Needs review** and is **not activated or indexed**. A wrong fee is worse than a missing one.
- **Fix legacy Hindi fonts**: Kruti Dev draws Hindi letters on Latin codes, so the text reads like "Hkkjrh; izkS|ksfxdh". A detector spots the odd letter pairs and a mapping table converts them to Unicode Hindi.
- **Tidy the text**: join hyphenated words and broken lines; split run-together superscripts such as "30thOctober".
- `make parse-report` lists the method, model, quality and flags for every file; the worst 10 are read by hand and logged.
- More: [PLAN PR 2.3 (2.3.8 to 2.3.10)](../../PLAN.md#pr-23--parser--l), [DESIGN §13 Parameters (OCR quality 0.8)](../../DESIGN.md#13-parameters)

## 5. Clean and label: what the text is and who it is for
![The trusted tree loses boilerplate, duplicates are linked instead of copied, rules extract metadata, a small AI fills gaps only when confident, personal data is masked, the version graph is updated and the document version is saved](05-clean-and-label.jpg)

- **Remove boilerplate**: a line that appears on more than 30% of a site's pages (footer, login marker) is dropped by its fingerprint.
- **Seen this text?** Same fingerprint, or a MinHash near-match (Jaccard 0.9 or more), means the file is **linked, not copied**, for example a circular re-uploaded in three folders. `/en/` and `/hi/` pages are linked as translations.
- **Metadata rules** (plain code first): `doc_type`, `authority` (1 Senate rules to 4 statistics), published date (also from the URL month), office, and `applies_to` from titles such as "for students enrolled from July 2022".
- **Anything missing?** Only then a **small AI guess** (`metadata.v1.md`) is used, and only at confidence 0.85 or more. Otherwise the document is generic and flagged for review. The AI never has the final say on who a rule applies to.
- **Mask and exclude**: personal phones, personal emails, roll numbers and Aadhaar-like numbers are masked; office contacts are kept. Recruitment and equipment or vendor tenders are dropped; mess and hostel tenders are kept (D-038).
- **Versions**: the text of a page seen last is the current one; older texts are superseded. Which rules a student follows comes from the rule register, not from words such as "in supersession of" (D-064). Status changes; rows are never deleted.
- More: [PLAN PR 2.4](../../PLAN.md#pr-24--clean-metadata-and-versions--l-riskiest), [DESIGN §7 Domain conventions](../../DESIGN.md#7-domain-conventions), [DESIGN §12 AI features](../../DESIGN.md#12-ai-features)

## 6. Cut along the document's own seams, then add context
![A clean version is split by block kind into clause, table-row and notice chunks, which get parents and stable ids, a context header, and are saved in the chunks table before embedding and indexing](06-chunks-and-headers.jpg)

- **What kind of block?** The chunker follows the document's structure, not a fixed character count.
  - **Clause chunks**: about 300 tokens; a clause over 450 is split with 1 to 2 sentences of overlap; pieces under 80 are merged. Clauses 6.2, 6.3 and 6.4 become separate chunks.
  - **Table-row chunks**: each row repeats its header, so "Admission Fee (One Time) 3,800" carries its column names. There is also one chunk for the whole table.
  - **Notice chunks**: title, date and first paragraph, so a small urgent line ("fee link activated 22 July") is findable on its own.
- **Parents and stable ids**: each small chunk points to a bigger parent (up to 1,200 tokens) the answer step can expand to. The chunk id is a UUID v5 of version, position and text hash, so the same text always gets the same id.
- **Context header**: a template line (document, cohort, section) is added to every chunk. A short AI sentence (at most 50 tokens, `context.v1.md`) is added only when the chunk points outside itself, such as "Such students shall pay...".
- **Chunks table** in Postgres keeps the text, page, box and section path. **Embed and index (C6)** turns header plus text into a meaning (dense) vector and a keyword (sparse) vector in Qdrant.
- More: [PLAN PR 2.5](../../PLAN.md#pr-25--chunking-and-context-headers--m), [DESIGN §13 Parameters](../../DESIGN.md#13-parameters), [full-project picture 5](../full-project/README.md)

## 7. One example: clause 6.3 from PDF to chunk
![A worked example: the PG Regulations PDF gives heading and paragraph blocks, C3 adds labels, one clause chunk gets a context header and a stable id, then is stored as a Qdrant point and a Postgres row that the source viewer uses to highlight page 14](07-worked-example.jpg)

- **PG Regulations PDF**: 41 pages with a text layer, so the PyMuPDF road; parse quality 0.97.
- **Blocks in the tree**: heading "6 Evaluation", heading "6.3 Attendance", then the clause paragraph.
- **Labels from C3**: `regulation`, authority 1, programs MTech, MSc and PhD, `regular` mode, `enrolled_from` 202207.
- **One clause chunk**: 286 tokens, page 14, a box on that page, `section_path` ["6 Evaluation", "6.3 Attendance"].
- **Context header**: "PG Regulations for students enrolled from July 2022 (regular mode). Section 6.3 Attendance." It is embedded with the text, so a question about MTech attendance matches even if the clause never says "MTech".
- **Qdrant point** (vectors plus cohort fields that the search filters on) and **Postgres chunk row** (text, header, page, box, previous, next, parent) share the same chunk id. The **Source viewer** uses page and box to highlight the exact passage behind a citation.
- More: [DATASET §7 Processed records](../../DATASET.md#7-processed-records-p29), [DESIGN §9.2 Qdrant](../../DESIGN.md#92-qdrant)

## Open question: DOCX and XLSX
- The crawler accepts and stores `docx` and `xlsx` (DATASET §11, STATUS decision on the polite fetcher), and a parse job is queued for them like any other file.
- DESIGN §5 lists no library for them, and PLAN PR 2.3 has no sub-task that parses them. Today they would reach the parser with no road.
- Options to decide in PR 2.3 (and log as a decision):
  1. **Docling** (already allowed in DESIGN §5 "only if PR 2.3 measures that it is needed") reads DOCX and XLSX into a similar tree.
  2. Small libraries such as `python-docx` and `openpyxl`: Word headings become heading blocks, sheets become table blocks. This needs a `contract-change` PR, because they are not on the allowed list.
  3. Skip them, mark them `needs_review`, and count them in the parse report first. This is the simplest choice if the first crawl holds only a handful.
- These pictures draw DOCX and XLSX as "stored only", which is the current truth.

## Built vs planned
| Part | Status | PR |
|---|---|---|
| Raw files saved by fingerprint, parse job queued | built (local folder; Vercel Blob in PR 2.6) | 2.1, 2.2 |
| Login-page skip, link following | built | 2.2 |
| Document tree and HTML parser | planned | 2.3.1 |
| PyMuPDF text, hidden-text strip, tables | planned | 2.3.2, 2.3.3 |
| OCR model choice (ADR), import, bulk GPU run, MinerU client | planned | 2.3.4 to 2.3.7 |
| Number cross-check, quality score, Hindi font fix, parse report | planned | 2.3.8 to 2.3.10 |
| DOCX and XLSX parser | not in the plan (open question) | none |
| Boilerplate, duplicates, metadata, AI gaps, version graph, masking | planned | 2.4 |
| Clause, table-row and notice chunks, parents, ids, context headers | planned | 2.5 |
| Embeddings, sparse vectors, Qdrant collection, upserts | planned | 2.6 |

## Words used
| Word | Meaning |
|---|---|
| Chunk | a small piece of a document (about 300 tokens) that search finds and the answer cites |
| Document tree | the one common shape every parser produces: headings, paragraphs, lists, tables, each with page, box and language |
| Text layer | real, selectable text inside a PDF; a scan is only a picture of text |
| OCR | reading text from a picture of a page |
| Layout OCR | OCR that also finds headings, paragraphs and table cells, not just words |
| MinerU | the hosted layout OCR service planned for new scanned PDFs |
| PyMuPDF | a Python library that reads PDF text, fonts, positions and tables |
| trafilatura | a library that finds the main article text of a web page |
| bbox | the box (x, y, width, height) where a passage sits on its page |
| sha256 / fingerprint | a short code computed from a file's bytes; same bytes, same code |
| Boilerplate | text repeated on many pages, like footers and menus |
| MinHash | a fast way to tell whether two texts are almost the same |
| Kruti Dev | an old Hindi font that stores letters as Latin codes, so raw text looks like gibberish |
| `applies_to` | which programs, modes and enrolment dates a rule is for |
| Token | a word piece; about 300 tokens is a long paragraph |
| UUID v5 | an id computed from content, so the same input always gives the same id |
| Context header | one line saying which document, cohort and section a chunk comes from |
| Dense / sparse vector | a list of numbers for meaning / a list of keyword weights, both used by hybrid search |

## Edit these diagrams
- Source: `diagrams.json` in this folder. Change it, then re-render from the repo root:
  `node .claude/skills/architecture-diagram/scripts/render.mjs docs/diagrams/files-to-chunks/diagrams.json`
- Or run `/architecture-diagram <scope>` again to update the set and this README.
- To tweak a picture by hand, open the `.excalidraw` file at https://excalidraw.com (menu, Open). Hand edits are lost on the next re-render, so copy lasting changes back into `diagrams.json`.
