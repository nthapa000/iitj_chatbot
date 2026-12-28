# Parse report

| status | method | reason | versions |
|---|---|---|---|
| done | html |  | 30050 |
| done | mineru |  | 3443 |
| needs_review | - | ocr_quality_too_low | 102 |
| needs_review | - | waits_for_layout_ocr | 89 |
| done | pymupdf |  | 64 |
| needs_review | - | empty_page | 6 |

## The 10 lowest-quality parsed documents

- 0.46 pymupdf https://iitj.ac.in/PageImages/Gallery/07-2026/Low_Resolution_IITJ_GlanceHindi_Final.pdf
  - 296 blocks, 3 tables, 40 pages
- 0.60 pymupdf https://iitj.ac.in/PageImages/Gallery/01-2025/Summer-Internship-Report-2024-638738374222493451.pdf
  - 58 blocks, 6 tables, 7 pages
- 0.60 pymupdf https://www.iitj.ac.in/PageImages/Gallery/01-2025/Summer-Internship-Report-2024-638738374222493451.pdf
  - 58 blocks, 6 tables, 7 pages
- 0.61 pymupdf https://iitj.ac.in/PageImages/Gallery/01-2025/Summer-Internship-report-2023-638738373906398009.pdf
  - 68 blocks, 1 tables, 8 pages
- 0.61 pymupdf https://www.iitj.ac.in/PageImages/Gallery/01-2025/Summer-Internship-report-2023-638738373906398009.pdf
  - 68 blocks, 1 tables, 8 pages
- 0.66 pymupdf https://iitj.ac.in/PageImages/Gallery/01-2025/FINAL-PLACEMENT-BROCHURE-2022-24-638739189649932201.pdf
  - 231 blocks, 90 tables, 19 pages
- 0.66 pymupdf https://www.iitj.ac.in/PageImages/Gallery/01-2025/FINAL-PLACEMENT-BROCHURE-2022-24-638739189649932201.pdf
  - 231 blocks, 90 tables, 19 pages
- 0.66 pymupdf https://iitj.ac.in/PageImages/Gallery/03-2025/AR_2018_19%20(Hindi).pdf
  - 700 blocks, 170 tables, 138 pages
- 0.66 pymupdf https://www.iitj.ac.in/PageImages/Gallery/03-2025/AR_2018_19%20(Hindi).pdf
  - 700 blocks, 170 tables, 138 pages
- 0.67 pymupdf https://iitj.ac.in/PageImages/Gallery/07-2026/Low_Resolution_IITJ_GlanceEnglish_Final.pdf
  - 404 blocks, 5 tables, 40 pages

## First 10 documents with flags

- https://alumni.iitj.ac.in/: hidden_html:1
- https://alumni.iitj.ac.in/: hidden_html:1
- https://alumni.iitj.ac.in/: hidden_html:1
- https://alumni.iitj.ac.in/: hidden_html:1
- https://alumni.iitj.ac.in/account?cid=462: hidden_html:1
- https://alumni.iitj.ac.in/account?cid=462: hidden_html:1
- https://alumni.iitj.ac.in/account?cid=462: hidden_html:1
- https://alumni.iitj.ac.in/account?cid=462: hidden_html:1
- https://dora.iitj.ac.in/givingback/campaigns/itinkerer/donate/: hidden_html:1
- https://dora.iitj.ac.in/givingback/campaigns/legacy/donate/: hidden_html:1

## With the bulk OCR output (PR 2.3b, 2026-12-28)

The MinerU output of the college GPU run (all 2,505 stored PDFs, none damaged) is imported and every
PDF is parsed again: 3,609 versions, 0 failed jobs, 40 to 60 minutes on the laptop with 8 processes.
After the last two review fixes only the 1,324 versions they can change were parsed once more. The
table at the top counts versions; the ones here count each file once.

| Tree used | Files | Pages | Mean quality |
|---|---|---|---|
| MinerU, checked against the PDF or marked as a scan | 2,404 | 26,869 | 0.977 |
| PyMuPDF (13 in the old Hindi font, 25 where the OCR lost too many numbers) | 38 | 1,569 | 0.682 |
| none, `needs_review`: scans the OCR read badly | 63 | 586 | - |

Before the import, 441 PDFs waited in `needs_review`; now 63 do. The longest are a 66-page contract
and two 48-page "IITJ at a glance" booklets; one is the house allotment rules (30 pages).

| Flag | Files | Blocks |
|---|---|---|
| `replaced_by_pdf_text`: a number was not printed at that place, the PDF text is used | 526 | 3,639 |
| `ocr_only`: a scan, nothing can confirm the numbers | 426 | - |
| `broken_tables` in scans | 44 | 87 |
| `dropped_number_mismatch`: a Hindi block with a wrong number, left out | 24 | 215 |

**Old check against the stricter one (D-055),** on a random sample of 170 PDFs of up to 150 pages
(130 of them checked trees with 28,390 lines of PDF text):

| | Number on the same page (D-052) | Number at its own place (D-055) |
|---|---|---|
| Blocks with a number that is not printed there | 159 | 72 |
| Lines of the PDF that are missing in the tree | 384 | 318 (1.1%) |

This sample was measured before the fixes of the second review. On another 64 files these fixes left
both numbers about the same (18 blocks before and after; 160 and 166 missing lines). They repair rare
but serious cases: scans with a footer, shadowed titles, page-wide tables, a dash read as 1. A
124-page report in the old Hindi font lost 925 lines before them and loses none now.

In the files we opened, most of the missing lines were never read by MinerU (for example the course
table on page 43 of one syllabus). The quality score sees that only when numbers are lost.

## Before the OCR import: review of the worst 10 (2026-12-22)

The first run showed the 10 lowest-quality documents were all PDFs where only a few pages have a
text layer (for example 1 text page out of 38). Quality is `0.7 x text pages / pages`, so they
scored 0.02 to 0.11. The rest of each file is scanned pages that PyMuPDF cannot read, so those
pages were silently missing from the tree.

| Quality of PyMuPDF trees (first run) | Versions | Pages |
|---|---|---|
| under 0.2 | 20 | 478 |
| 0.2 to 0.5 | 59 | 946 |
| 0.5 to 0.7 | 2,959 | 41,326 |

Fix (D-048): a quality floor of 0.35. A PDF scoring at or below it (half or fewer of its pages are
text) ends `needs_review` with reason `mostly_scanned` and waits for MinerU like the pure scans.
57 versions moved from `done` to `needs_review` (3,038 pymupdf trees became 2,981). The lowest
PyMuPDF quality now left is 0.37. Other documents with flags are web pages with 1 hidden element
(D-046); no problem.

## Before the OCR import: run notes

- 33,754 parse jobs, all done, none dead. First run: 30,050 html, 3,038 pymupdf, 666 needs_review.
  After the floor: 30,050 html, 2,981 pymupdf, 723 needs_review.
- Reading raw files was the slow part on this laptop (first open of each file, about 0.1 s,
  probably Windows Defender); 6 parallel drain processes fixed it. The parser itself takes
  about 7 ms per page and about 0.3 s per PDF.
- Parallel writers exposed a race in `put_parsed` (same file at two URLs, same key); fixed with a
  private temporary name per write and a stress test.
- After the self-review fixes (D-050: hidden text inside table cells, hyphen rule next to numbers)
  all 33,754 versions were parsed again with no errors; the counts above did not change.
