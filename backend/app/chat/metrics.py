"""The numbers of the dashboards, read from the message log (OPERATIONS section 2, PR 8.1.2).

Nothing is counted twice: each answer is one row of `messages`, which already holds its status,
stage times, cache, tokens, cost and degradation level.
"""

from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.public import now

ANSWERS = "from messages where role = 'assistant' and created_at >= :since"
PANELS = {
    "traffic": f"""
        select cast(created_at at time zone 'Asia/Kolkata' as date) as day, count(*) as answers,
               max(per_minute) as busiest_minute
        from (select created_at, count(*) over (partition by date_trunc('minute', created_at))
                  as per_minute {ANSWERS}) as timed
        group by 1 order by 1
    """,
    "statuses": f"""
        select status, count(*) as answers,
               round(100.0 * count(*) / sum(count(*)) over (), 1) as percent
        {ANSWERS} group by status order by answers desc
    """,
    "stages": """
        select key as stage, count(*) as answers,
               percentile_disc(0.5) within group (order by cast(value as int)) as p50_ms,
               percentile_disc(0.95) within group (order by cast(value as int)) as p95_ms
        from messages, jsonb_each_text(latency_ms)
        where role = 'assistant' and created_at >= :since
        group by key order by key
    """,
    "cache": f"""
        select count(*) as answers, count(cache) as answered_from_cache,
               round(100.0 * count(cache) / nullif(count(*), 0), 1) as hit_percent
        {ANSWERS}
    """,
    "tokens": f"""
        select cast(created_at at time zone 'Asia/Kolkata' as date) as day, model,
               sum(cast(tokens->>'in' as int)) as tokens_in,
               sum(cast(tokens->>'out' as int)) as tokens_out,
               coalesce(sum(cost_usd), 0) as cost_usd
        {ANSWERS} and model is not null group by 1, 2 order by 1, 2
    """,
    "levels": f"""
        select coalesce(degrade_level, 0) as level, count(*) as answers
        {ANSWERS} group by 1 order by 1
    """,
}


# One panel over the last `days` days, as rows of names and values.
async def read_panel(engine: AsyncEngine, name: str, days: int) -> list[dict]:
    since = now() - timedelta(days=days)
    async with engine.connect() as connection:
        rows = await connection.execute(text(PANELS[name]), {"since": since})
        return [dict(row) for row in rows.mappings()]
