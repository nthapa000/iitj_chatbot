# Parser (C2): architecture in pictures

> The parser turns one saved file (a web page or a PDF) into one common document tree, so every later stage reads the same shape whatever the file was.
> Made with `/architecture-diagram` on 2026-12-22 from `docs/ARCHITECTURE.md` §3, `docs/DESIGN.md` §9 and §10, `docs/PLAN.md` PR 2.3, `docs/STATUS.md` D-037 and D-044 to D-047, and the code in `backend/ingestion/parser/`. Status: **partly built**. The HTML and text-PDF readers, the tidy-up, the parse handler and the report script exist on branch `p2/2.3-parser` (PR 2.3a, not yet committed). The OCR readers are planned (PR 2.3b).

## In one minute
- When the crawler saves a new version of a file, it queues a **parse job**. The parse handler reads the stored file and picks a reader by file type.
- **HTML pages** and **PDFs that have a text layer** are read today. Both produce the same **document tree**: headings, paragraphs, lists and tables, each with a page, a position box and a language.
- **Scans, Word and Excel files** are not read yet. They are marked `needs_review` and wait for the OCR part (PR 2.3b).
- The tree is tidied, saved once as a JSON file, and its method, quality and status go into Postgres. `make parse-report` counts the results and lists the worst files.
- Nothing here calls an AI model. It is plain code, and running it twice gives the same result.

## How to read the pictures
- Read left to right, top to bottom. Arrows show what moves where; the words on an arrow say what moves.
- Colour shows the kind of part; each picture has a key at the bottom.
- A dashed border means planned, not built yet. A dashed arrow means it happens in the background or later.

## 1. The parser: one saved file becomes one document tree
![A new version queues a parse job; the handler picks the HTML parser, the PDF reader, or needs_review; the readers make a document tree saved to Postgres and a JSON file](01-parser-big-picture.jpg)

- **Raw files**, the **Parse job** and the crawler are built (PR 2.2). The **Parse handler** reads the file named by the job's version id.
- **Which file type?** sends HTML to the **HTML parser**, a PDF with text to the **PDF reader (PyMuPDF)**, and everything else to **needs_review**.
- Both readers write the same **Document tree**. This is the key idea: later stages never care where the tree came from.
- **needs_review** files wait for **Layout OCR** (MinerU API or the college GPU). That part is planned, so it is dashed.
- The tree is saved as a **Parsed JSON file**, and a **Postgres record** keeps the method, quality, pages and status. **Clean and label (C3)** is the next stage and is not built yet.
- More: [Flows](../../DESIGN.md#10-flows), [Data model](../../DESIGN.md#9-data-model)

## 2. Inside the PDF reader: from a text PDF to blocks
![A PDF with a text layer has hidden text dropped and old Hindi fonts fixed, then headings, paragraphs and tables are found and sorted into a document tree; a scan goes to needs_review](02-reading-a-text-pdf.jpg)

- **Has a text layer?** A scan has none, so it goes to **needs_review** (`scan_waits_for_ocr`) and is not guessed at.
- **Drop hidden text** removes white text and text under 2 pt. A hidden instruction inside a PDF never reaches the model (AGENTS §3 rule 8).
- **Fix old Hindi fonts** turns Kruti Dev letters back into Unicode Hindi, keeping digits as they are so numbers still match the source.
- **Spot headings and clauses**: a line 15% bigger than the body text is a heading, and numbers like 6.3 are kept as clause anchors for citations.
- **Find ruled tables** keeps the header row, and carries it onto the next page when a table continues.
- The tree's quality is at most **0.7**, because this is a guess from font sizes. The layout OCR result replaces it later.
- More: [Parameters](../../DESIGN.md#13-parameters), [PLAN PR 2.3](../../PLAN.md#pr-23--parser--l)

## 3. After reading: tidy, label, save, report
![Reader output is tidied and given a language, becoming the document tree, saved as a JSON file and a Postgres record; unusable files go to needs_review; a parse report reads Postgres](03-tree-and-what-is-saved.jpg)

- **Tidy the text** joins words split at a line end, splits glued dates like "30thOctober", and collapses spaces.
- **Mark language** gives each block `hi` when more than half its letters are Devanagari, otherwise `en`.
- **needs_review** reasons are `error_page`, `empty_page`, `unreadable_pdf`, `scan_waits_for_ocr` and `waits_for_layout_ocr`. The reason is saved with the status, so nothing is silently dropped.
- The **Parsed JSON file** is named by the file's sha256 and the method, so running the parse again writes the same file (G4).
- **Parse report** (`make parse-report`) counts files by method and reason and lists the 10 lowest-quality files, so a person can check them.
- More: [Data model](../../DESIGN.md#9-data-model)

## Built vs planned
| Part | Status | PR |
|---|---|---|
| Parse job and crawler that queues it | built | 2.2 |
| Document tree, HTML parser | built (uncommitted) | 2.3.1 |
| PyMuPDF helper pass and text-PDF tree, Hindi font fix | built (uncommitted) | 2.3.2, 2.3.3, 2.3.9 |
| Parse handler and parse report | built (uncommitted) | 2.3a, 2.3.10 |
| OCR comparison and ADR | planned | 2.3.4 |
| Layout OCR import, bulk GPU run, MinerU API | planned | 2.3.5 to 2.3.7 |
| Number cross-check and quality score for OCR | planned | 2.3.8 |
| Clean and label (C3) | planned | 2.4 |

## Words used
| Word | Meaning |
|---|---|
| Document tree | our common shape for a parsed file: blocks with type, page, position and language |
| Text layer | the real words stored inside a PDF; a scanned PDF has only a picture |
| Kruti Dev | an old Hindi font that stores Latin letters but draws Devanagari |
| Hidden text | white or tiny text a person cannot see but a program can read |
| needs_review | a status that keeps a file away from students until it is read or checked |
| Quality | a score from 0 to 1 for how far the tree can be trusted |
| sha256 | the fingerprint of a file's bytes; the same bytes always give the same name |

## Edit these diagrams
- Source: `diagrams.json` in this folder. Change it, then re-render from the repo root:
  `node .claude/skills/architecture-diagram/scripts/render.mjs docs/diagrams/parser/diagrams.json`
- Or run `/architecture-diagram parser` again to update the set and this README.
- To tweak a picture by hand, open the `.excalidraw` file at https://excalidraw.com (menu, Open). Hand edits are lost on the next re-render, so copy lasting changes back into `diagrams.json`.
