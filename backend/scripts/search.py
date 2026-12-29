"""Look into the index: the best passages for a question, by meaning and by keywords.

make search q="hostel fee for M.Tech"
"""

import asyncio
import sys

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.corpus.public import get_previews
from app.llm_gateway.public import embed
from app.retrieval.public import search_dense, search_sparse

TOP = 5
SNIPPET_CHARS = 100


async def main(question: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        (vector,) = await embed([question])
        found = {
            "by meaning": await search_dense(engine, vector, settings.embed_model, TOP),
            "by keywords": await search_sparse(engine, question, TOP),
        }
        for name, hits in found.items():
            previews = await get_previews(engine, [hit.chunk_id for hit in hits])
            print(f"\n{name}:")
            for hit in hits:
                doc_id, title, passage = previews[hit.chunk_id]
                snippet = " ".join(passage.split())[:SNIPPET_CHARS]
                print(f"  {hit.score:7.3f}  {doc_id}  {title}\n           {snippet}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]), loop_factory=asyncio.SelectorEventLoop)
