"""The golden files, `data/golden/<category>.jsonl`: reading, writing, splitting and checking."""

import hashlib
import os
import re
from pathlib import Path

from pydantic import ValidationError

from app.shared.public import mask
from evals.schema import GoldenCase

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "data" / "golden"
# Three of every ten cases are kept for releases (EVALS section 5).
TEST_TENTHS = 3
# Questions may carry a made-up roll number, which ends in 999.
INVENTED_ROLL = re.compile(r"\b[a-z]\d{2}[a-z]{2,4}999\b", re.IGNORECASE)


# Which split a case is in: fixed by its id, so it never moves.
def split_of(case_id: str) -> str:
    digest = hashlib.sha1(case_id.encode(), usedforsecurity=False).hexdigest()
    return "test" if int(digest, 16) % 10 < TEST_TENTHS else "dev"


# Every case of the folder, and a line for each thing that is wrong with the files.
def load_cases(folder: Path) -> tuple[list[GoldenCase], list[str]]:
    cases, problems = [], []
    for path in sorted(folder.glob("*.jsonl")):
        ids = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            where = f"{path.name}:{number}"
            try:
                case = GoldenCase.model_validate_json(line)
            except ValidationError as error:
                first = error.errors()[0]
                problems.append(f"{where}: {'.'.join(map(str, first['loc']))} {first['msg']}")
                continue
            if case.category != path.stem:
                problems.append(f"{where}: a {case.category} case in the {path.stem} file")
            cases.append(case)
            ids.append(case.case_id)
        if ids != sorted(ids):
            problems.append(f"{path.name}: not sorted by case_id")
    return cases, problems


# Write one category's file, one case a line, sorted by id.
def save_cases(folder: Path, category: str, cases: list[GoldenCase]) -> None:
    ordered = sorted(cases, key=lambda case: case.case_id)
    lines = [case.model_dump_json(exclude_defaults=False) + "\n" for case in ordered]
    path = folder / f"{category}.jsonl"
    # Written beside it and swapped in, so that a stopped save keeps the old file.
    draft = path.with_name(path.name + ".tmp")
    draft.write_text("".join(lines), encoding="utf-8", newline="\n")
    os.replace(draft, path)


# Whether a case holds a number or address of a real person.
def holds_personal_data(case: GoldenCase) -> bool:
    quoted = [span.quote for span in case.gold_spans] + case.must_contain
    typed = [case.question] + [turn.text for turn in case.turns or []]
    # Made-up roll numbers are taken out of what was typed; anything else masked is real.
    checked = quoted + [INVENTED_ROLL.sub("", text) for text in typed]
    return any(mask(text) != text for text in checked)


# What is wrong across cases: an id or a question used twice, or personal data.
def check_cases(cases: list[GoldenCase]) -> list[str]:
    problems, ids, asked = [], set(), {}
    for case in cases:
        if case.case_id in ids:
            problems.append(f"{case.case_id}: this id is used twice")
        ids.add(case.case_id)
        turns = tuple(turn.text for turn in case.turns or [])
        key = (
            " ".join(case.question.lower().split()),
            case.cohort.model_dump_json() if case.cohort else "",
            turns,
        )
        first = asked.setdefault(key, case.case_id)
        if first != case.case_id:
            problems.append(f"{case.case_id}: the same question as {first}")
        if holds_personal_data(case):
            problems.append(f"{case.case_id}: holds personal data")
    return problems
