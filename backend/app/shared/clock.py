"""The only place "today" comes from. Tests freeze time by patching now()."""

from datetime import date, datetime, timedelta, timezone

# India has no daylight saving, so a fixed +05:30 offset is exact and needs no tz database.
INDIA_TIME = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


# Current moment in Asia/Kolkata.
def now() -> datetime:
    return datetime.now(INDIA_TIME)


# Today's date in Asia/Kolkata; academic-year logic reads this and nothing else.
def today() -> date:
    return now().date()
