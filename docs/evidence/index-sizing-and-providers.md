# Size of the search index, and free model services (2026-12-29)

## Size (measured)
39,112 random half-precision vectors of 1024 numbers and the real chunk text (46 MB), in `pgvector/pgvector:pg16`.

| Part | Size |
|---|---|
| Other tables (chunks 74 MB, document versions 38 MB, documents 10 MB) | 127 MB |
| Vector table with its HNSW index (102 MB of it) | 210 MB |
| Keyword side as full text with a GIN index (stand-in for the sparse vectors) | about 97 MB |
| One index version and the other tables | about 440 MB |
| During a rebuild (two index versions) | about 750 MB of Neon's 1,024 MB |

Real vectors change the values, not the size. The job table grows with every crawl and is not counted: it starts empty in production.

## Free embedding services (official pages, read on 2026-12-29)
| Service | Free allowance | Trains on our input | Card |
|---|---|---|---|
| Cloudflare Workers AI `bge-m3` (1024) | 10,000 neurons a day; about 12M tokens in 2 days | no | not stated; to see at sign-up |
| Google Gemini | free tier | yes, people may read it | no billing account needed |
| Voyage | 200M tokens | yes, unless opted out (needs a card) | only to opt out |
| Cohere trial | 1,000 calls a month, not for production | opt-out by hand | no |
| Jina | 10M tokens once (less than our 12M) | no | not stated |

**Pick: Cloudflare `bge-m3`.** It costs nothing at our size and does not train on our data. No page measures Hinglish retrieval, so the golden set decides.

## Later (rerank and chat)
- Rerank: Cloudflare `bge-reranker-base` (same daily allowance, no training; Hindi quality unknown) or Jina (10M once).
- Chat: Groq free and Cloudflare Workers AI as each other's fallback. Both have small daily caps.
