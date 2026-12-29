"""The builds of the search index: one is live, one may be in the making (blue-green, p44)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.shared.public import today

# Days an old build is kept, so that a swap can be undone; the next rebuild drops it sooner.
KEEP_OLD_DAYS = 7

OPEN = """
    select status, index_version, embed_model from index_versions
    where status in ('live', 'building')
"""
ADD = """
    insert into index_versions (index_version, status, embed_model)
    values (:name, :status, :model)
"""
# Only one caller at a time creates or swaps builds.
LOCK = "select pg_advisory_xact_lock(hashtext('index_versions'))"


# The live and the building one, as {status: (name, model)}.
async def open_builds(connection: AsyncConnection) -> dict[str, tuple[str, str]]:
    rows = await connection.execute(text(OPEN))
    return {row.status: (row.index_version, row.embed_model) for row in rows}


# The name of the build that answers, or None before the first write.
async def live_build(engine: AsyncEngine) -> str | None:
    async with engine.connect() as connection:
        live = (await open_builds(connection)).get("live")
    return live[0] if live else None


# The model whose vectors the live build holds, or None before the first write.
async def live_model(engine: AsyncEngine) -> str | None:
    async with engine.connect() as connection:
        live = (await open_builds(connection)).get("live")
    return live[1] if live else None


# "idx_2026_12_29", then "idx_2026_12_29_2" for the next build of the same day.
async def add_build(connection: AsyncConnection, status: str, model: str) -> str:
    base = "idx_" + today().strftime("%Y_%m_%d")
    used = set(
        (await connection.execute(text("select index_version from index_versions"))).scalars()
    )
    name, number = base, 1
    while name in used:
        number += 1
        name = f"{base}_{number}"
    await connection.execute(text(ADD), {"name": name, "status": status, "model": model})
    return name


# The builds that take vectors of this model; the very first call creates the live one.
async def writable_builds(engine: AsyncEngine, embed_model: str) -> list[str]:
    async with engine.begin() as connection:
        await connection.execute(text(LOCK))
        builds = await open_builds(connection)
        if "live" not in builds:
            builds["live"] = (await add_build(connection, "live", embed_model), embed_model)
    names = [
        builds[s][0] for s in ("live", "building") if s in builds and builds[s][1] == embed_model
    ]
    if not names:
        raise ValueError(f"the index was built with another model than {embed_model}: make reindex")
    return names


# Start a new build, or go on with the one in the making if it uses the same model.
# The database has room for two builds, so an old one goes before a new one is filled.
async def start_build(engine: AsyncEngine, embed_model: str) -> str:
    async with engine.begin() as connection:
        await connection.execute(text(LOCK))
        building = (await open_builds(connection)).get("building")
        if building and building[1] == embed_model:
            return building[0]
        await connection.execute(
            text("delete from index_versions where status in ('building', 'old')")
        )
        return await add_build(connection, "building", embed_model)


# Make the build in the making the live one, in one step.
async def swap_builds(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text(LOCK))
        if "building" not in await open_builds(connection):
            raise ValueError("there is no build to swap in")
        await connection.execute(
            text(
                "update index_versions set status = 'old', retired_at = now() where status = 'live'"
            )
        )
        await connection.execute(
            text("update index_versions set status = 'live' where status = 'building'")
        )


# Undo the last swap: the newest old build answers again. Returns its name.
async def roll_back(engine: AsyncEngine, embed_model: str) -> str:
    newest = """
        select index_version, embed_model from index_versions where status = 'old'
        order by retired_at desc limit 1
    """
    async with engine.begin() as connection:
        await connection.execute(text(LOCK))
        old = (await connection.execute(text(newest))).one_or_none()
        if old is None:
            raise ValueError("there is no old build to go back to")
        name, model = old
        if model != embed_model:
            raise ValueError(f"{name} was built with {model}: set EMBED_MODEL to it first")
        await connection.execute(
            text(
                "update index_versions set status = 'old', retired_at = now() where status = 'live'"
            )
        )
        statement = "update index_versions set status = 'live', retired_at = null "
        await connection.execute(text(statement + "where index_version = :name"), {"name": name})
    return name


# Delete the old builds past their week (their points go with them); returns their names.
async def drop_old_builds(engine: AsyncEngine) -> list[str]:
    statement = """
        delete from index_versions
        where status = 'old' and retired_at < now() - make_interval(days => :days)
        returning index_version
    """
    async with engine.begin() as connection:
        return list((await connection.execute(text(statement), {"days": KEEP_OLD_DAYS})).scalars())


# The live build and how often its points have changed; None when there is no live build.
async def live_state(engine: AsyncEngine) -> str | None:
    query = "select index_version || '.' || revision from index_versions where status = 'live'"
    async with engine.connect() as connection:
        return (await connection.execute(text(query))).scalar_one_or_none()
