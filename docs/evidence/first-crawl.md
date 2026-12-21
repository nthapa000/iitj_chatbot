# First real crawl (PR 2.2.5)

Run from the owner's laptop on 2026-12-19 to 2026-12-21, politely (D-036: user agent `AskIITJ-bot`, no contact address, robots rules, one request per second per host). Numbers are from the local database and the raw folder at the end of the crawl. Scripts and logs lived in the session scratchpad and are not part of the repository.

## What was crawled

| Item | Value |
|---|---|
| Raw files | 31,051: 28,483 HTML, 2,505 PDF, 63 Word |
| Documents (distinct URLs) | about 16,200 |
| Versions | about 33,700 (see "Version churn") |
| `students` run | 17:53 Dec 19 to 08:11 Dec 20 (14 h 18 min); 15,454 URLs: 14,843 new versions, 85 same hash, 28 not modified (304), 316 failed, 57 refused, 125 not found |
| `executive-education` and `repository` runs | started again after a crash, stopped by the owner on Dec 21 before they finished; their pages overlap the whole site (the menus link every page) |
| Gap fill (Dec 21) | 368 listed URLs fetched once each at 2 requests a second: 183 saved (145 PDFs, 22 pages), 33 not found, 39 refused, 113 failed |

Hosts with pages: `iitj.ac.in` and `www.`, `intranet` (files linked from public pages), `events`, `old`, `library`, `erponline`, `home`, `onlinedegree`, `erp`, `alumni`, `khel-khel-mein-vigyan`, and single pages from `ignus`, `ir`, `marudhara`, `jckif`, `techpark`, `ayurtech`, `dora`, `mm`.

## What went wrong and was fixed

- A hidden login marker on every page made the crawler treat all pages as login pages (fixed, commit `fix(crawler): stop treating the hidden login marker as a login page`).
- A network error stopped a whole source; network errors are now retried and reported per URL (commit `fix(crawler): retry network errors and report them per url`).
- Raw crawled files were committed by mistake and then untracked (commit `chore(crawler): stop tracking crawled raw files`).
- The TLS intermediate certificate of `iitj.ac.in` is missing; the bundled Sectigo certificate fixes it (D-031).
- A crawl chain was cut when a session ended; the sources were restarted from the seeds because the frontier keeps its seen set in memory only.

## What the site looks like (findings)

- Every menu links the whole site, so every source ends up crawling the whole site. The source split mostly decides which pages are fetched first.
- Two language copies (`/en/`, `/hi/`) and variants (`?lg=`, `?ep=`, `?dsl=`) multiply the pages (D-039). 3,591 `/hi/` against 4,380 `/en/` documents at one point; Hindi pages are real translations.
- The library catalogue (Koha, `libraryopac.iitj.ac.in`) is a separate host with 32,000 or more records; the crawl held about 2% of them (D-040).
- The sitemap is a 500-URL sample, so it cannot give totals. Soft 404s are pages titled "Error".
- Dead links often answer 302 to `/Home/Error404`; of 113 failures in the gap fill, 106 were these.

## Completeness check (link closure)

I read every link in 28,461 stored pages. 16,366 allowed URLs were linked but never fetched: 10,177 library catalogue, 2,490 `gallery.iitj.ac.in`, 2,190 `www.` copies of stored pages, and 1,509 real candidates (672 plain, 232 Hindi, 630 query). After the gap fill (about 170 files saved), a re-scan of the new pages found 12 new unseen links, mostly old flipbook pages. Details and the skipped groups are in D-041.

Not reachable even on the college VPN: `alpha`, `oa`, `aide`, `github`, `home1`, `librdv`, `scholar` (about 40 URLs). `intranet` answers 403 on its home page.

## Version churn

16,000 documents but 33,000 or more versions: pages whose bytes change on every visit (tokens, dates, menu markers) got a new version and a new raw file each time. 10,724 documents had more than one version at one point. This is storage and parse waste, not new content. Proposed fix: a new version only when the cleaned text changes (D-041, PR 2.4).

## Open for the next PRs

- PR 2.3 reads about 2,500 PDFs: PyMuPDF helper pass, then bulk GPU OCR as a separate manual job (D-037).
- PR 2.4 decides Hindi copies, query variants, `www.` duplicates, the catalogue and gallery hosts, and the version rule (D-039, D-040, D-041).
- Crawler gaps left alone: redirects (301/302) count as failures, so three trailing-slash redirects were lost; the 316 failures of the `students` run are unchecked, probably mostly dead redirects.
- The VPN page has no public install guide; the bot points to the network team (D-042).
