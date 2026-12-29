"""The kill switch and the pin from the command line (FR12, until the admin console of P10).

make retire doc=<doc id> reason="..."   take a document and its copies out of search at once
make pin doc=<doc id> reason="..."      mark a document to come first
"""

import argparse
import asyncio
import getpass

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import DatabaseSettings
from app.corpus.public import pin_document, retire_document
from app.retrieval.public import delete_versions


# Retire in the corpus first, then empty the index: a running index job then sees "retired".
async def retire(engine: AsyncEngine, doc_id: str, by_admin: str, reason: str) -> None:
    versions = await retire_document(engine, doc_id, by_admin, reason)
    removed = await delete_versions(engine, versions)
    print(f"retired {len(versions)} versions, removed {removed} passages from the index")


async def main(arguments: argparse.Namespace) -> None:
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        if arguments.action == "retire":
            await retire(engine, arguments.doc, arguments.by, arguments.reason)
        else:
            await pin_document(engine, arguments.doc, arguments.by, arguments.reason)
            print(f"pinned {arguments.doc}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["retire", "pin"])
    parser.add_argument("--doc", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--by", default=getpass.getuser())
    asyncio.run(main(parser.parse_args()), loop_factory=asyncio.SelectorEventLoop)
