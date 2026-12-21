"""Tests for reading enabled sources back from the database and marking a source as crawled."""

from sqlalchemy import text

from app.corpus.public import SourceEntry, enabled_sources, mark_crawled, upsert_sources


# A source entry with the given id, plan and switch.
def entry(source_id: str, plan: str = "pages", enabled: bool = True) -> SourceEntry:
    return SourceEntry(
        source_id=source_id,
        base_url="https://iitj.ac.in/office-of-academics/en/",
        office="academics",
        crawl_plan=plan,
        seeds=["academics", "Fee-Structure"],
        authority_default=1,
        enabled=enabled,
    )


async def test_enabled_sources_returns_only_enabled_ones_with_their_seeds(engine):
    await upsert_sources(engine, [entry("a"), entry("b", "notices"), entry("c", enabled=False)])
    found = await enabled_sources(engine)
    assert sorted(source.source_id for source in found) == ["a", "b"]
    assert found[0].seeds == ["academics", "Fee-Structure"]
    assert {source.source_id: source.crawl_plan for source in found} == {
        "a": "pages",
        "b": "notices",
    }


async def test_mark_crawled_sets_last_crawl_and_robots_ok_and_survives_a_reload(engine):
    await upsert_sources(engine, [entry("a")])
    await mark_crawled(engine, "a")
    await upsert_sources(engine, [entry("a")])  # reloading sources.yaml must not undo it
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                text("select last_crawl_at is not null, robots_ok from sources")
            )
        ).one()
    assert tuple(row) == (True, True)
