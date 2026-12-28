# MinerU vs PyMuPDF comparison (PR 2.3.4)

**What was compared:** the MinerU 3.4.5 output (pipeline backend, all 2,505 stored PDFs, run on the college GPU) against our PyMuPDF tree of the same file (PR 2.3a). Nothing here calls a network or a model. The script is `backend/scripts/ocr_compare.py` (`uv run python scripts/ocr_compare.py <mineru_out.zip> <mineru_extras.zip> <report.md> [per_file.csv]`); the logic is in `backend/ingestion/parser/compare.py`. The zips are read in place and are not in Git. File names below are the first 8 characters of the sha256.

**How numbers are compared:** every number and date in the content text of each side (MinerU table HTML, list items and captions included; for the "lost" direction MinerU's headers, footers and page numbers count too). "Only in this reading" means the number is in one tree and not in the other. A real difference in a number is the risk the project cares about (AGENTS §3 rule 2), so this is the measure that matters most.

**Groups** (by how the PDF was made): `english_text_layer` (has a text layer, no Kruti Dev), `hindi_text_layer` (text layer with Devanagari, MinerU run in `ocr` mode), `kruti_dev` (legacy Hindi font, our converter ran), `mostly_scanned` (half or fewer pages have text; quality at or below the 0.35 floor of D-048), `scan` (no text layer, nothing from PyMuPDF).

## Findings

1. **For English text-layer PDFs the two readers agree on numbers in most files.** Of 1,632 files, 1,040 have exactly the same numbers and 1,345 differ by at most 3 numbers each way. 161 files have only MinerU-only numbers, 109 only PyMuPDF-only numbers, 322 have both. So MinerU is not wholesale better or worse on numbers; a per-block check is needed, which is what 2.3.8 builds.
2. **Where they differ, tables carry most of it.** Leaving out the scans, 8,190 of 10,607 MinerU-only numbers are in table blocks. MinerU reads tables from an image of the table, so its table cells are not guaranteed to be the text layer. This is the reason the number cross-check is required for every MinerU table.
3. **Headings: MinerU is clearer on designed documents.** PyMuPDF guesses headings from font size, so posters and brochures break into fragments (`Advanced Materi`, `ials and Future Tec`, `in tech.`). MinerU gives whole headings (`Overview`, `REGISTRATION DETAILS`). On plain typed documents PyMuPDF is fine. Counts: MinerU has more headings in 762 files, PyMuPDF in 513; MinerU finds none in 349 files (mostly short notices).
4. **Tables: neither wins everywhere.** PyMuPDF finds more tables (more in 252 files, MinerU in 120), but only ruled ones, and some are nested duplicates (a known nit). PyMuPDF gives clean row lists with a header on simple ruled tables. MinerU handles forms and brochures better and keeps the table as HTML. About a quarter of MinerU tables (4,349 of 17,815 over all files) have no HTML body. These are not failures: MinerU joins a table that runs over several pages, puts all rows in the block of the first page and leaves an empty block on each later page. All 4,349 are the first content block on their page, and 88% of the words under them are in the earlier table. So a row from a later page must not be cited with the first page (2.3.5, 2.3.8).
5. **Kruti Dev files: MinerU text is not usable.** Mean Devanagari share is 0.01 for MinerU and 0.08 for PyMuPDF over all 193 files (most are mostly English with some Hindi). In 8 files PyMuPDF has more than 30% Devanagari and MinerU less than 10%. Numbers match in most files (148 of 193), because digits are Latin in these fonts, so the number check cannot catch this; a Devanagari-share check can.
6. **Scans: MinerU is the only source.** 407 scan files, 2.5 million characters, 913 tables, 1,849 headings; there is nothing to cross-check against, so they stay lower confidence. English scans ran with the Hindi OCR model and show OCR errors in the file tested by the server agent.
7. **Mostly scanned PDFs (34):** MinerU recovers 3.5 times the text PyMuPDF has (759,516 against 217,474 characters), because it OCRs the image pages that PyMuPDF skips.
8. **Gaps:** MinerU has no block for 80 pages of the English files (mostly blank pages), 64 in the Hindi group and 61 in the scans.

## Hand check (12 files read by eye)

| file | what I looked at | result |
|---|---|---|
| 2ba32b1d (MBA brochure, 23 pages) | headings | MinerU 76 whole headings; PyMuPDF 622 fragments. MinerU better |
| d0931880 (course flyer, 1 page) | headings and table | PyMuPDF headings cut mid-word; MinerU whole. MinerU better |
| 5227a554 (tender notice, 53 pages) | headings and first table | MinerU headings follow the clause numbers; PyMuPDF table rows are clean, MinerU table is correct HTML. MinerU better for headings, equal for tables |
| e8724d73 (quotation notice, 12 pages) | headings and tables | MinerU 10 headings, PyMuPDF 2; MinerU table reads the "Estimate Cost 6,27,182/-" form; PyMuPDF's first table is only the letterhead. MinerU better |
| ee87d3c9 (shortlist table, 2 pages) | headings and table | MinerU has no headings; PyMuPDF table has clean header and rows. PyMuPDF better for the table |
| 0a10431a (14 pages, quality 0.05) | mostly scanned | PyMuPDF has 1 block; MinerU has the tables with salary and ranking figures. MinerU only source |
| 75bc57d3 (1 page list) | OCR of a list page | MinerU read the list, but many of its numbers differ from the text layer (also 617 only in PyMuPDF), so numbers here need review |
| 723708fd, 9efbadcb (Kruti Dev) | text | MinerU is Latin gibberish (`kkjrh;...`); the PyMuPDF plus converter text is correct Hindi |

Scans and the bank notice, read against the page image by the coding agent on 2026-12-28 (the owner has not re-read them):

| file | what is on the page | result |
|---|---|---|
| 1514ee72 (scan) | office order, 28 March 2025 | every number and date correct |
| 2b05f90b (scan) | notification with a 5-row table | every number, date and table row correct |
| 043988c5 | bank notice, 5 rows and a header, Rs. 25.00 crore, 10 November 2026 | every number, date and table row correct |

Flaws seen in these three: some words glued together, noise from signatures and stamps, and small spelling errors (`Ouotation`). No wrong digit.

## Limits of this comparison
- A number counts as "only in one reading" also when it is split or merged differently (`1.1.51.1.6`), so the counts are an upper bound on real differences.
- PyMuPDF text contains nested-table duplicates (a known nit) and page furniture; neither changes which numbers exist.
- Headings and tables are counted, not graded; the grade is the hand check above, a small sample.
- Hindi OCR quality (wrong characters such as `प्रद्योगिकी`, mixed digits `2०२2`) is not measured here; it can only be cross-checked for text-layer files.

# Numbers by group


### english_text_layer (1632 files)

| measure | MinerU | PyMuPDF |
|---|---|---|
| headings | 29500 | 20089 |
| tables | 13258 | 14609 |
| characters | 34739290 | 36966224 |
| numbers only in this reading | 6469 | 5051 |

- files with at least one MinerU-only number: 483
- MinerU-only numbers that are in a table: 5145
- MinerU tables without a body: 3208
- pages MinerU has no block for: 80

| file | MinerU-only numbers | PyMuPDF-only numbers | tables M/P | headings M/P |
|---|---|---|---|---|
| baca24fa | 1601 | 6 | 23/28 | 45/1 |
| 8e12788b | 613 | 7 | 77/271 | 785/303 |
| 0f210e7e | 259 | 2 | 28/20 | 57/15 |
| 75bc57d3 | 214 | 617 | 1/1 | 0/0 |
| 18d1cba0 | 173 | 1 | 19/5 | 29/37 |
| 36eb6861 | 130 | 312 | 109/109 | 3/0 |
| 8bd133d0 | 116 | 5 | 168/160 | 1237/958 |
| 3609726f | 87 | 105 | 2/2 | 3/0 |
| e47a5772 | 85 | 85 | 6/6 | 0/0 |
| c7cd7643 | 83 | 1 | 2/0 | 136/161 |

### hindi_text_layer (239 files)

| measure | MinerU | PyMuPDF |
|---|---|---|
| headings | 4994 | 6919 |
| tables | 2296 | 2732 |
| characters | 7959712 | 8502653 |
| numbers only in this reading | 1265 | 544 |

- files with at least one MinerU-only number: 80
- MinerU-only numbers that are in a table: 801
- MinerU tables without a body: 542
- pages MinerU has no block for: 64

| file | MinerU-only numbers | PyMuPDF-only numbers | tables M/P | headings M/P |
|---|---|---|---|---|
| aadf1f28 | 167 | 57 | 30/25 | 440/815 |
| 56f6e547 | 152 | 29 | 93/92 | 569/1176 |
| 405bad9e | 149 | 16 | 147/163 | 757/680 |
| 4e6204b5 | 104 | 3 | 32/32 | 10/11 |
| bb61ddac | 102 | 1 | 37/37 | 8/11 |
| 5554f3b6 | 96 | 6 | 30/30 | 19/8 |
| f1e9044b | 59 | 41 | 383/638 | 44/1161 |
| b6da8c23 | 45 | 13 | 35/34 | 29/72 |
| 739ee176 | 42 | 162 | 35/78 | 527/874 |
| 399c50b1 | 37 | 1 | 324/333 | 66/302 |

### kruti_dev (193 files)

| measure | MinerU | PyMuPDF |
|---|---|---|
| headings | 2746 | 2750 |
| tables | 1038 | 1522 |
| characters | 4115841 | 3529582 |
| numbers only in this reading | 799 | 590 |

- files with at least one MinerU-only number: 39
- MinerU-only numbers that are in a table: 617
- MinerU tables without a body: 385
- pages MinerU has no block for: 14

| file | MinerU-only numbers | PyMuPDF-only numbers | tables M/P | headings M/P |
|---|---|---|---|---|
| 592044c1 | 203 | 24 | 109/102 | 120/409 |
| f9086d7d | 116 | 32 | 109/101 | 97/559 |
| b6029a29 | 95 | 90 | 46/46 | 129/114 |
| 9efbadcb | 75 | 84 | 39/111 | 142/14 |
| 07a1a713 | 61 | 61 | 59/72 | 212/123 |
| 0b863824 | 43 | 39 | 50/59 | 169/30 |
| aa58a139 | 42 | 36 | 45/142 | 133/17 |
| 99b1eafe | 28 | 39 | 36/46 | 148/51 |
| 723708fd | 25 | 30 | 42/128 | 196/29 |
| 1576a6af | 21 | 1 | 10/7 | 1/8 |

### mostly_scanned (34 files)

| measure | MinerU | PyMuPDF |
|---|---|---|
| headings | 331 | 535 |
| tables | 310 | 168 |
| characters | 759516 | 217474 |
| numbers only in this reading | 2074 | 197 |

- files with at least one MinerU-only number: 24
- MinerU-only numbers that are in a table: 1627
- MinerU tables without a body: 58
- pages MinerU has no block for: 6

| file | MinerU-only numbers | PyMuPDF-only numbers | tables M/P | headings M/P |
|---|---|---|---|---|
| 1eca73a3 | 794 | 33 | 47/4 | 103/404 |
| 1ee2ba06 | 289 | 108 | 86/5 | 35/39 |
| 0a10431a | 216 | 0 | 6/0 | 8/0 |
| dc1123bb | 128 | 0 | 17/0 | 1/3 |
| 1fcfda7b | 113 | 0 | 0/0 | 8/0 |
| 0f7d69d3 | 88 | 0 | 15/2 | 3/5 |
| 304264e7 | 80 | 0 | 20/2 | 2/8 |
| 964501b3 | 51 | 1 | 16/4 | 9/4 |
| 048dd4c5 | 49 | 0 | 17/13 | 12/12 |
| 64b02ec6 | 37 | 9 | 10/0 | 3/9 |

### scan (407 files)

| measure | MinerU | PyMuPDF |
|---|---|---|
| headings | 1849 | 0 |
| tables | 913 | 0 |
| characters | 2538612 | 0 |
| numbers only in this reading | 17915 | 0 |

- files with at least one MinerU-only number: 407
- MinerU-only numbers that are in a table: 11197
- MinerU tables without a body: 156
- pages MinerU has no block for: 61

| file | MinerU-only numbers | PyMuPDF-only numbers | tables M/P | headings M/P |
|---|---|---|---|---|
| 9bc61133 | 754 | 0 | 21/0 | 0/0 |
| 9e0ec2bc | 623 | 0 | 10/0 | 163/0 |
| 70ae101e | 316 | 0 | 5/0 | 1/0 |
| c7825937 | 288 | 0 | 31/0 | 41/0 |
| 3ce05944 | 265 | 0 | 8/0 | 0/0 |
| 4547639e | 227 | 0 | 5/0 | 8/0 |
| 803cb072 | 224 | 0 | 21/0 | 8/0 |
| 2c55edd3 | 203 | 0 | 7/0 | 0/0 |
| ee1f4e77 | 198 | 0 | 4/0 | 27/0 |
| db0b21ed | 192 | 0 | 4/0 | 0/0 |
