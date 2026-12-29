"""Questions offered on an empty chat, by the season of the institute's year (FR10)."""

from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.shared.public import today

FILE = Path(__file__).with_name("suggestions.yaml")
MOST = 4


@lru_cache
def calendar() -> dict:
    return yaml.safe_load(FILE.read_text(encoding="utf-8"))


# Whether the day falls in a season given as MM-DD to MM-DD; one may run over the new year.
def in_season(season: dict, day: date) -> bool:
    start, end, now = season["from"], season["to"], f"{day:%m-%d}"
    return start <= now <= end if start <= end else now >= start or now <= end


# The questions of the season first, then the ones for any time.
def all_questions(lang: str) -> list[str]:
    language = "hi" if lang == "hi" else "en"
    day = today()
    seasonal = [s[language] for s in calendar()["seasons"] if in_season(s, day)]
    questions = [question for group in seasonal for question in group]
    return questions + calendar()["always"][language]


# As many as fit on an empty chat.
def suggest(lang: str) -> list[str]:
    return all_questions(lang)[:MOST]
