# Crawler: architecture in pictures

> The crawler is the only part of AskIITJ that talks to the IIT Jodhpur website. It finds official pages and files, saves what is new or changed, and queues the next stage. Nothing downstream can answer a question without what it saves.
> Made with `/architecture-diagram` on 2026-12-19 from `docs/ARCHITECTURE.md`, `docs/DESIGN.md` (flow F1, section 8.1), `docs/DATASET.md` section 11, `docs/STATUS.md` (D-031 to D-036) and the code in `backend/ingestion/crawler/` and `backend/ingestion/scheduler/`. Status: built (PR 2.2); the parser that reads the saved files is planned (PR 2.3).

## In one minute
- A timer (Vercel Schedules) or a developer asks for a crawl. That only adds jobs to a queue; it does not crawl.
- A worker takes one job at a time. Each job crawls one source: it starts at a few official pages, then follows links and the site's sitemap.
- For each address the crawler asks politely (1 request per second), checks whether anything changed, and saves only new content.
- Saved content is never overwritten. A changed page becomes a new version and the old one stays. A page that is gone twice in a row is marked retired, never deleted.
- Each new version adds a parse job for the next stage.

## How to read the pictures
- Read left to right, top to bottom. Arrows show what moves where; the words on an arrow say what moves.
- Colour shows the kind of part; each picture has a key at the bottom.
- A dashed border means planned, not built yet. A dashed arrow means it happens in the background or later.

## 1. The crawler in one picture
![A timer or developer queues crawl jobs; a worker runs the crawler, which asks the IIT Jodhpur website and saves files and versions](01-crawler-big-picture.jpg)

- **Vercel Schedules** call the **Schedule route** three ways: `notices` every 15 minutes, `pages` daily, `full` weekly. The route is protected by a secret and only queues jobs.
- A **Developer** can queue the same jobs by hand with `make crawl plan=notices`.
- The **Job queue** (a table in Postgres) holds one crawl job per source. The **Worker** takes one job at a time and stops it after 30 minutes if it is stuck.
- The **Crawler** talks to the **IIT Jodhpur website** and saves two things: **Raw files** and the **Documents and versions** records.
- Each new version queues a parse job. The **Parser** is dashed because it does not exist yet (PR 2.3).
- More: [flow F1, changed document](../../DESIGN.md), [component list](../../ARCHITECTURE.md)

## 2. What happens to one web address
![A flow chart of the checks every URL goes through, from the to-do list to saved version and new links](02-one-url-journey.jpg)

- **Allowed?** combines three checks: the allow-list (https on iitj.ac.in), the exclusions list, and robots.txt. The site has no robots.txt, so that check passes.
- **Wait for our turn** is the 1 request per second rule. A request to **Ask the site** sends the saved ETag and date, so an unchanged page costs one request.
- **What came back?** has three exits: 304 (unchanged, stop), 404 or the site's fake "Error..." page (count a miss; the second one in a row retires the document), and 200 (new bytes).
- A 200 is **fingerprinted** (sha256). **New content?** compares it with every version already stored. If new, it is saved, a parse job is queued, and its links join the to-do list.
- Refused URLs (not allowed, too big, wrong type, login page) are skipped and reported. The crawl goes on.

## 3. The crawler's rules and what it keeps
![Six rules apply before every request, then four things are written for each new version](03-crawler-rules-and-data.jpg)

- The six rules: **Allow-list**, **Exclusions** (tenders, recruitment, RTI), **robots.txt**, **1 request per second**, **Retry with backoff** (3 tries, then give up on that URL only), and **Size and type limits** (50 MB; HTML, PDF, DOCX, XLSX).
- The user agent is `AskIITJ-bot` with no personal contact address (owner's choice, D-036).
- A new version writes four things: the **Raw files** (named by their fingerprint), a **Documents** row per URL, a **Versions** row per fingerprint, and a **Jobs** row for the parse stage.
- Old versions are never changed or deleted. Status changes (current, superseded, retired) are the only edits.
- More: [crawl etiquette](../../DATASET.md), [crawl rules for agents](../../../AGENTS.md)

## Built vs planned
| Part | Status | PR |
|---|---|---|
| Polite fetcher (allow-list, robots, 1 req/s, backoff, limits) | built | 2.2 |
| Change detection (ETag, sha256, new version, parse job) | built | 2.2 |
| Frontier (seeds, sitemap, links, fake-404 and login checks, retire on 404) | built | 2.2 |
| Crawl plans, schedule route, Vercel Schedules entries | built (needs `CRON_SECRET` in Vercel) | 2.2 |
| Worker that runs crawl jobs on production | planned (runs locally with `make worker`) | 2.6 |
| Parser that reads each new version | planned | 2.3 |
| Store raw files in Vercel Blob instead of a local folder | planned | 2.6 |

## Words used
| Word | Meaning |
|---|---|
| Source | One official starting point in `data/sources/sources.yaml`, for example the Office of Academics. |
| Seed | A page the crawl starts from. |
| Sitemap | A list of pages the website publishes about itself. |
| ETag | A label the website puts on a page version; sending it back lets the site say "unchanged". |
| 304 | The website's answer "nothing changed since you last asked". |
| Fingerprint (sha256) | A short code computed from a file's bytes; the same file always gives the same code. |
| Version | One saved copy of a document with one fingerprint. |
| Retired | Taken out of use after the page was gone twice in a row; the rows stay. |
| robots.txt | A file where a website tells crawlers what to skip; iitj.ac.in has none. |

## Edit these diagrams
- Source: `diagrams.json` in this folder. Change it, then re-render from the repo root:
  `node .claude/skills/architecture-diagram/scripts/render.mjs docs/diagrams/crawler/diagrams.json`
- Or run `/architecture-diagram <scope>` again to update the set and this README.
- To tweak a picture by hand, open the `.excalidraw` file at https://excalidraw.com (menu, Open). Hand edits are lost on the next re-render, so copy lasting changes back into `diagrams.json`.
