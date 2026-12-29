# Chunk report (PR 2.5, 2026-12-29)

All 3,843 indexed documents were cut on the laptop, twice, with identical chunk ids and no failed
job. The numbers below come from `python scripts/chunk_report.py`.

39,112 chunks of 3,843 documents; table size 74 MB.

Tokens per chunk (estimate): p10 78, median 307, p90 389, p99 447, largest 696. Under 30: 1,132. Over 500: 27.

Chunks per document: median 1, p90 14, p99 166.

| kind | chunks | median tokens |
|---|---|---|
| clause | 29,021 | 311 |
| table | 7,457 | 279 |
| page | 1,441 | 158 |
| notice | 904 | 110 |
| table_row | 173 | 24 |
| faq | 116 | 336 |

## The 10 documents with the most chunks

- 969 (program) https://intranet.iitj.ac.in/acad_website/pg_curriculum/PG_Booklet_July_2019_updated_20Aug19.pdf
- 960 (dept_page) https://iitj.ac.in/PageImages/Gallery/03-2025/IITJ_AR_2022_2023_Hindi.pdf
- 903 (institutional_data) https://iitj.ac.in/PageImages/Gallery/03-2025/IITJ_AR_2021_2022_English_FINAL.pdf
- 781 (institutional_data) https://iitj.ac.in/PageImages/Gallery/03-2025/IITJ%20Annual%20Report_Hindi_FY2020_21.pdf
- 745 (notice) https://iitj.ac.in/PageImages/Gallery/01-2026/new_cghs_rate_wef_13102025.pdf
- 735 (institutional_data) https://iitj.ac.in/PageImages/Gallery/03-2025/IITJ_AR_2022_2023_English.pdf
- 714 (institutional_data) https://events.iitj.ac.in/icemd/files/Abstract Booklet_ICEMD-2026_IIT Jodhpur.pdf
- 683 (dept_page) https://iitj.ac.in/PageImages/Gallery/03-2025/IITJ_AR_2019-20_Hindi.pdf
- 576 (institutional_data) https://iitj.ac.in/PageImages/Gallery/03-2025/IITJ%20Annual%20Report_English_FY2020_21.pdf
- 488 (institutional_data) https://events.iitj.ac.in/icam2026/assets/downloads/i-CAM%20Abstract%20Book%2021.10.2026.pdf

## Outliers, reviewed

- **The documents with the most chunks** are annual reports, a curriculum booklet, a medical rate
  list and two abstract books. They are long documents, not a fault of the cut.
- **Under 30 tokens (1,132, 3%):** short clauses, names, captions, and page headers that the OCR
  read as headings.
- **Over 500 tokens (27):** a short rest added to the piece before it, mostly in Hindi files and
  reference lists. The largest is 696.

## What is not in any chunk

Every text line of 25 or more characters and every table cell of the cut documents was looked up in
the chunks. After the fixes, about 46,000 characters are missing, against about 670,000 before
them: "Copy to" lists of letters and lists of contents (dropped on purpose), rows of punctuation,
and titles that the parser repeated from the course before.

## Known limits

- A table that runs onto the next page is not joined (D-069).
- One course structure file still has a course card under the heading of its annexure.
- A copy that becomes the chosen one later gets its chunks only when PR 2.6.4 is built (D-071).

