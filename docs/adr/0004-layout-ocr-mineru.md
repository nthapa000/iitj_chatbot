# 0004. Layout OCR for PDFs: MinerU, and which tree wins

- **Status:** Accepted
- **Date:** 2026-12-24
- **Links:** DESIGN §5, §12, §20 · PLAN PR 2.3.4, 2.3.5 to 2.3.8 · deck p24, p27, p37 · STATUS D-037, D-049, D-051, D-052, D-055 · evidence `docs/evidence/ocr-comparison.md`

## Context
- 2,505 stored PDFs: about 1,870 with a text layer, 193 in a legacy Hindi font (Kruti Dev), about 440 scanned or mostly scanned. Tables, headings and clause numbers are the chunk boundaries and citation anchors, so the reader of PDFs decides answer quality (deck p37).
- PyMuPDF (PR 2.3a) is free and fast but guesses headings from font size and finds only ruled tables. Scans it cannot read at all.
- The owner ran MinerU 3.4.5 (pipeline backend) on every PDF on the college GPU (about 80 GPU-hours). The comparison over all 2,505 files is in `docs/evidence/ocr-comparison.md`: for English text-layer files the numbers agree in 1,040 of 1,632 files and differ by at most 3 in 1,345; MinerU gives cleaner headings on brochures and forms; its table cells come from an image of the table, so they need a check; on Kruti Dev files its text is unusable; on scans it is the only source.
- Licences: MinerU is Apache-2.0 with credit and scale conditions; its model weights (PDF-Extract-Kit) are AGPL-3.0; PyMuPDF is AGPL-3.0. Fine for internal parsing where we use the outputs and do not serve the models; to confirm with a lawyer before any public launch.

## Decision
We use MinerU as the layout reader for PDFs: the open model on the college GPU for the bulk run (done) and for later batches, and the hosted MinerU API for every new or changed PDF and Office file after launch. MinerU is a tool we call, not a library we import and not a model behind `llm_gateway`; its output is imported into the document tree (PR 2.3.5). Which tree a PDF uses is decided by plain code (D-052):
1. **Text-layer PDF:** the MinerU tree. Every number in a MinerU block must be printed at the block's own place in the PDF, as often as the block has it; dates, times and decimals must match as a whole, and letters inside a number ("5oo") fail. A block's place is its box, on every page it goes on to, plus lines that no other block covers and that have its words (the box of a list covers only its first item); a caption is found by its words. A block that fails, or that holds hidden text, is replaced by the exact PDF lines at that place, and by the PDF table where there is one. Hindi blocks are never replaced, because the PDF text of Hindi is often broken: a Hindi block that fails is left out and counted. A block with no PDF text under it (an image) is kept and marked `ocr_only`. The other direction gives the quality: the share of the PDF's numbers that MinerU also read, where letterheads, footers and page numbers count as read (PR 2.3.8).
2. **Kruti Dev PDF** (flag `legacy_hindi_converted`, at least 10% of its letters): the PyMuPDF tree with our converter, because MinerU's text is Latin gibberish there.
3. **Scan, or mostly scanned (quality at or below 0.35):** the MinerU tree, marked lower confidence; nothing can be cross-checked. Text that a scanner guessed is not exact: it never confirms or replaces anything, it can only mark a block `numbers_unconfirmed`.
4. **MinerU failed, or blank page:** the PyMuPDF tree, or `needs_review` when there is none.

## Alternatives considered
| Option | Why not |
|---|---|
| PyMuPDF only | cannot read 440 scans; headings break into fragments on posters and brochures |
| MinerU for everything, no check | table cells and scan text are OCR; a wrong digit would break the number rule (AGENTS §3 rule 2) |
| Tesseract in the worker image (the old plan) | weaker on tables and layout; no table structure; needs a system package in the image |
| Chandra OCR 2, PaddleOCR-VL, Qwen3-VL-8B, Docling | not run: the owner chose MinerU and ran it on all files before the comparison (D-051); public information only, so none has measured evidence here. Revisit if MinerU's Hindi OCR proves too weak |
| Hosted vision LLM for every page | cost and no exact-number guarantee; AGENTS §3c keeps exact things in code |

## Consequences
- **Good:** one reader gives structure and tables for most files; every MinerU number is checked against the text layer; the worker image needs no OCR engine.
- **Bad:** MinerU's Hindi OCR is imperfect (wrong characters, mixed digits) and cannot be cross-checked on scans; about a quarter of its tables are empty blocks, because a table over several pages is joined into the block of its first page; the hosted API needs a token that expires every 90 days; AGPL weights and PyMuPDF are a launch risk.
- **We must now:** build 2.3.5 (import `content_list.json` into a `mineru` tree; a table over several pages is split back into pages, or says up to which page it goes on, so a citation never names the wrong page), 2.3.7 (API client with timeout and a daily page budget; its variable is added then) and 2.3.8 (number checks in both directions); store raw MinerU output once by sha256 so re-chunking never re-runs OCR; add `MINERU_API_TOKEN` to Vercel (the owner runs `vercel env add`); mark ADR 0003's Tesseract text as superseded by this one; revisit the licences before public launch.
