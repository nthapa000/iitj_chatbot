# 0006. Look a number up on published lists, by exact match, in code

- **Status:** Accepted
- **Date:** 2026-12-30
- **Links:** DESIGN §9, §17 · PLAN PR 6.5 · D-038, D-096

## Context
Applicants and students ask whether their number is on a published shortlist, selection or waiting list. The index hides the rows of such lists (D-063), rightly: searching them freely would let anyone browse other people's results. A scan of the parsed documents found 341 with a column of roll or application numbers, among them annual reports and Senate minutes that must never be searchable this way.

## Decision
We keep a separate table with one row per number on a published list: a SHA-256 of the normalised number, the page, a status only if it is one of a few known words, and whether the list was read reliably. No name and no number is stored. Code, never a model, takes one full number from the question, looks for exactly that hash and answers with a fixed sentence and the official link. Only notices, office pages and programme pages whose title or first lines say shortlist, selection, waiting list, merit list, interview or written test are read; anything about discipline, probation, dues, health or minutes is refused.

## Alternatives considered
| Option | Why not |
|---|---|
| Index the lists for normal search | anyone could browse other people's results |
| Let the model read the list | numbers must be exact, and they must not reach a model |
| Store the numbers in clear | a dump of the table would be a list of people; exact match needs only a hash |
| Signed-in students only | shuts out outside applicants (D-038) |

## Consequences
- **Good:** no listing, prefix or name search is possible; the number is in no log, memory or model call. The fixed answer, which names the lists and pages, is stored with a signed-in student's conversation and goes when they delete it.
- **Bad:** a hash of a short, regular number can be guessed by trying them all, so the hash protects against reading the table, not against a determined attacker with a copy of it; the lists are public anyway. A scanned list can be read wrongly, so "not found" never means "not selected".
- **We must now:** run `scripts/load_lists.py` where the data lives, and keep the lookup limits. Rows go when their version is retired (by the kill switch or two 404s) or leaves the index; the query also reads only current versions.
