# OCR route for PDFs: architecture in pictures

> How AskIITJ will turn every PDF, including scanned ones with tables, into text it can search and cite: a one-time bulk run on the college GPU over every stored PDF, then the hosted MinerU API for every new or changed PDF after launch, with a free text-layer check on the numbers.
> Made with `/architecture-diagram` on 2026-12-19 from `docs/PLAN.md` (PR 2.3), `docs/STATUS.md` (D-037, D-038), `docs/ARCHITECTURE.md`, `docs/DESIGN.md` §5, §9, §12, §13 and the crawler code in `backend/ingestion/crawler/`. Status: partly built (the crawler and the raw files exist; every reader is planned for PR 2.3).

## In one minute
- The crawler already saves every PDF it finds, named by its fingerprint.
- Every stored PDF, text or scanned, is read once, in bulk, on the college GPU server with an open-source layout OCR model.
- After launch, every new or changed PDF goes to the MinerU API. There are few of them, far below its 5,000 files a day.
- Both use the same kind of layout model, so old and new documents end up in the same document tree.
- The free PyMuPDF text layer checks the OCR numbers where a page has one, and is the fallback when the API is down. HTML pages keep their own parser.

## How to read the pictures
- Read left to right, top to bottom. Arrows show what moves where; the words on an arrow say what moves.
- Colour shows the kind of part; each picture has a key at the bottom.
- A dashed border means planned, not built yet. A dashed arrow means it happens in the background or later.

## 1. How a PDF gets read: bulk once, then MinerU
![The crawler saves a PDF; the first bulk run goes to the college GPU, later PDFs go to the MinerU API; PyMuPDF checks the numbers; matches become the document tree, mismatches wait in needs_review](01-ocr-route-big-picture.jpg)

- **Crawler** and **Raw files** are built (PR 2.2). Everything to the right is planned.
- **Bulk or new?** The **first bulk run** sends every stored PDF to the **College GPU server**. PDFs found **after launch** go to the **MinerU API**.
- **PyMuPDF text layer** (dashed arrow) is free and local. It reads the numbers and dates a PDF already stores, so the OCR result can be compared with them.
- **Numbers match? yes:** the result becomes the **Document tree** (headings, tables, page and position) and goes on to chunking (PR 2.5). **no:** **Wait in needs_review** until a person checks it.
- **HTML pages** keep our own parser; moving them to MinerU is still open (its limit is 100 HTML files a day).
- More: [AI features](../../DESIGN.md#12-ai-features), [Stack](../../DESIGN.md#5-stack)

## 2. The one-time bulk run on the college GPU
![Stored PDFs are copied to the GPU server, read by a layout OCR model, stored once, imported into the tree and checked; mismatches wait in needs_review](02-bulk-gpu-run.jpg)

- **Pick the model first:** PR 2.3.4 compares five options on about 15 PDFs (the scans, fee and calendar tables, one Hindi file) and records the winner in an ADR.
- **Copy PDFs to server:** only public documents go there.
- **Layout OCR model** on two A30 GPUs (cn01) reads every page and finds tables, headings and their positions.
- **Store output once** by fingerprint, model and version, so changing the chunker later never means running OCR again.
- **Numbers match?** Where a page also has a text layer, the OCR numbers and dates are compared with it. A mismatch goes to **Wait in needs_review** and is not shown to students.
- The first crawl so far has 6,099 PDF pages; the bulk run is sized after the crawl finishes.

## 3. New PDFs after launch: the MinerU API
![A scheduled crawl finds a new PDF, its stored bytes are uploaded to MinerU, the result is downloaded, imported and checked; if MinerU fails the file waits for the next GPU batch](03-new-pdfs-mineru-api.jpg)

- **Scheduled crawl** (notices every 15 minutes) finds a **New or changed PDF** and queues a parse job; that part is built.
- **Upload stored bytes** to MinerU's pre-signed link, instead of giving MinerU the iitj.ac.in address: the site's certificate chain is incomplete, and we parse exactly the file we stored.
- **MinerU API** runs the `vlm` model with OCR and tables on. A test on 19 Dec 2026 read the scanned bank notice in about 20 seconds with every amount and date right.
- **Done in time? no** (API down, daily quota used, or the 90-day token expired): the file waits for the next GPU batch. Nothing breaks; it is just read later.
- **Done in time? yes:** **Download result**, **Import into tree** (the same tree as the bulk run), then the same **Numbers match?** check.
- More: [Parameters](../../DESIGN.md#13-parameters) (OCR quality to accept: 0.8)

## Built vs planned
| Part | Status | PR |
|---|---|---|
| Crawler, scheduled crawls, raw files, parse jobs | built | 2.2 |
| PyMuPDF text layer (checker and fallback) | planned | 2.3.2, 2.3.3 |
| OCR model comparison and ADR | planned | 2.3.4 |
| Import of layout-OCR output into the document tree | planned | 2.3.5 |
| Bulk run on the college GPU | planned | 2.3.6 |
| MinerU API client with fallback | planned | 2.3.7 |
| Number cross-check and needs_review | planned | 2.3.8 |
| Chunking | planned | 2.5 |

## Words used
| Word | Meaning |
|---|---|
| Text layer | the real words stored inside a PDF; a scanned PDF has none, only a picture |
| OCR | optical character recognition: reading the words out of a page image |
| Layout OCR model | an OCR model that also finds tables, headings and reading order |
| Fingerprint | the sha256 hash of a file's bytes; same bytes, same name |
| Document tree | our common shape for a parsed file: headings, paragraphs, tables, page and position |
| bbox | bounding box: where a block sits on the page, so a citation can highlight it |
| needs_review | a status that keeps a version away from students until a person checks it |
| Pre-signed link | a temporary upload address that MinerU gives us for one file |
| ADR | Architecture Decision Record: a short note of a design choice and why |

## Edit these diagrams
- Source: `diagrams.json` in this folder. Change it, then re-render from the repo root:
  `node .claude/skills/architecture-diagram/scripts/render.mjs docs/diagrams/ocr-route/diagrams.json`
- Or run `/architecture-diagram ocr route` again to update the set and this README.
- To tweak a picture by hand, open the `.excalidraw` file at https://excalidraw.com (menu, Open). Hand edits are lost on the next re-render, so copy lasting changes back into `diagrams.json`.
