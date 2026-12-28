# Personal data report (PR 2.4b, 2026-12-29)

The rules of D-063 ran over the 4,119 documents that PR 2.4a had chosen for the index.
No real name or number is written in this file.

## What leaves the index

| Group | Documents |
|---|---|
| Tenders that are not about the mess, canteens or transport | 172 |
| Lists of staff salaries | 72 |
| Student directory pages | 20 |
| Report on beneficiaries, two lists of former students, one set of minutes about single students | 4 |
| Hindi annual reports of 2012 to 2018, whose English report is indexed | 6 |
| **Left out now** | **274** |
| **Indexed** | **3,845** |

## What is hidden in the documents that stay

| Kind | Count |
|---|---|
| Lists of students or applicants, known by their header | 675 tables, 14,088 rows |
| Lists known by their numbers | 170 tables, 4,913 rows |
| Single rows in other tables (mostly Senate minutes) | 96 rows in 22 tables |
| Lists in paragraphs | 19 paragraphs in 8 documents |
| Private and student email addresses | 2,733 |
| Mobile numbers | 257 |
| Names beside a roll number in running text | 103 |
| Single roll, application and Aadhaar-like numbers | 65 |

## Checks

- Scrubbing a second time changes nothing, in any document. The slowest document takes about 3 seconds.
- A search with other patterns over the result found no roll number, no parent's name and no list row
  with an application number. It found three mobile-like numbers: the two pages that keep them on
  purpose, and one damaged by OCR.
- An agent read samples of what is left and what is lost, and another reviewed the code. Together they
  found lists with Hindi or damaged headers, two old forms of roll numbers, lists in paragraphs, hidden
  thesis defences, hidden "no candidate found" answers and patterns that could be made very slow. All
  of these are fixed and have a test. A second review found nothing that blocks the merge.
- An excluded file can have a copy at another address. No text of a name list or salary list that is
  left out is indexed from a second address.

## Known gaps

See the last point of D-063.
