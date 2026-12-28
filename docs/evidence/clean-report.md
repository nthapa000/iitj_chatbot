# Clean report (PR 2.4a, 2026-12-29)

All 33,754 stored versions (16,192 addresses) went through the clean stage on the laptop, with no failed job.
Nothing was fetched from the website, no OCR ran, and no raw file or row was removed.

## What is indexed

| | Versions |
|---|---|
| Stored | 33,754 |
| With usable text and no reason to skip | 24,560 |
| **Indexed: each text once** | **4,119** (2,763 web pages, 1,356 PDFs) |

| Reason for not indexing | Versions | Example |
|---|---|---|
| `excluded` | 5,585 | old site, library catalogue, photo gallery, recruitment, staff orders |
| `no_content` | 2,828 | only a title, "Coming soon", "click here" |
| `error_page` | 378 | "Something went wrong", sample text |
| `default_page` | 206 | the site shows another office's page under a wrong address |
| `not_parsed` | 197 | 89 Word files and 102 badly read scans that wait for OCR, 6 empty pages |

## Checks

- Every page has exactly one current text.
- The same run once more gave the same facts for every version and the same 4,119 documents.
- The 2019 academic regulations are stored in 17 versions at several addresses and indexed once, as
  `07-2025/Academic_Regulations_Final_03_09_2019.pdf`.
- After the first run, agents read samples from every group of skipped, merged and kept documents and
  compared all 2,874 web pages that were indexed then with their original. Other agents tried to
  refute each finding. What was confirmed is fixed or listed in D-062.
- Dropping the menus cut the text of the web pages from 32.4 to 22.3 million characters.

## Known gaps

- `Circular_65.pdf` (exam code of conduct), 17 Senate minutes and other scans could not be read well
  enough and wait for a better OCR run.
- Pages that only show an embedded sheet (doctors' schedule, phone book) have no text to index.
- Student lists and personal numbers are still in the text; PR 2.4b removes them. Nothing is indexed or
  shown before that.
