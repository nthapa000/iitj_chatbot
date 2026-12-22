# Parse report

| status | method | reason | versions |
|---|---|---|---|
| done | html |  | 30050 |
| done | pymupdf |  | 2981 |
| needs_review | - | scan_waits_for_ocr | 571 |
| needs_review | - | waits_for_layout_ocr | 89 |
| needs_review | - | mostly_scanned | 57 |
| needs_review | - | empty_page | 6 |

## The 10 lowest-quality parsed documents

- 0.37 pymupdf https://iitj.ac.in/PageImages/Gallery/07-2025/Contract-details455-638870449473615607.pdf
  - 8 blocks, 8 tables, 15 pages
- 0.37 pymupdf https://www.iitj.ac.in/PageImages/Gallery/07-2025/Contract-details455-638870449473615607.pdf
  - 8 blocks, 8 tables, 15 pages
- 0.39 pymupdf https://iitj.ac.in/PageImages/Gallery/02-2026/STI-2425-IIT-JODHPUR-639062281067315583.pdf
  - 31 blocks, 28 tables, 52 pages
- 0.39 pymupdf https://www.iitj.ac.in/PageImages/Gallery/02-2026/STI-2425-IIT-JODHPUR-639062281067315583.pdf
  - 31 blocks, 28 tables, 52 pages
- 0.41 pymupdf https://iitj.ac.in/PageImages/Pages/03-2025/f439d803-6106-4d83-94e8-3495c95baf2e.pdf
  - 22 blocks, 7 tables, 12 pages
- 0.41 pymupdf https://www.iitj.ac.in/PageImages/Pages/03-2025/f439d803-6106-4d83-94e8-3495c95baf2e.pdf
  - 22 blocks, 7 tables, 12 pages
- 0.42 pymupdf https://iitj.ac.in/PageImages/Gallery/03-2025/Civil-Department-Brochure-638768569230798671.pdf
  - 29 blocks, 3 tables, 20 pages
- 0.42 pymupdf https://iitj.ac.in/PageImages/Gallery/07-2025/115New-Administrative-Structure-638869684723442059.pdf
  - 84 blocks, 0 tables, 5 pages
- 0.42 pymupdf https://www.iitj.ac.in/PageImages/Gallery/03-2025/Civil-Department-Brochure-638768569230798671.pdf
  - 29 blocks, 3 tables, 20 pages
- 0.42 pymupdf https://www.iitj.ac.in/PageImages/Gallery/07-2025/115New-Administrative-Structure-638869684723442059.pdf
  - 84 blocks, 0 tables, 5 pages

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


## Review of the worst 10 (2026-12-22)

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

## Run notes

- 33,754 parse jobs, all done, none dead. First run: 30,050 html, 3,038 pymupdf, 666 needs_review.
  After the floor: 30,050 html, 2,981 pymupdf, 723 needs_review.
- Reading raw files was the slow part on this laptop (first open of each file, about 0.1 s,
  probably Windows Defender); 6 parallel drain processes fixed it. The parser itself takes
  about 7 ms per page and about 0.3 s per PDF.
- Parallel writers exposed a race in `put_parsed` (same file at two URLs, same key); fixed with a
  private temporary name per write and a stress test.
- After the self-review fixes (D-050: hidden text inside table cells, hyphen rule next to numbers)
  all 33,754 versions were parsed again with no errors; the counts above did not change.
