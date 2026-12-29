"""The truth table of the rule register: which student gets which regulation and amendments."""

from datetime import date
from pathlib import Path

import pytest

from app.corpus.public import load_rule_register
from app.corpus.rules import Rule, RuleSet, choose_rules

REGISTER_FILE = Path(__file__).parents[3] / "data" / "sources" / "rule_register.yaml"
REGISTER = load_rule_register(REGISTER_FILE)
TODAY = date(2026, 12, 29)
RULES = [
    Rule(entry.id, entry.title, entry.doc_type, entry.applies_to, entry.effective_from)
    for entry in REGISTER
    if entry.doc_type in ("regulation", "amendment")
]
CIRCULARS = ["circular-51", "circular-52"]


# The ids of the base regulation, the amendments in force and the upcoming ones.
def rules_of(program: str, joined: int, today: date = TODAY) -> tuple:
    found: RuleSet = choose_rules(RULES, program, joined, today)
    base = found.base.rule_id if found.base else None
    return base, *([rule.rule_id for rule in part] for part in (found.amendments, found.upcoming))


@pytest.mark.parametrize(
    ("program", "joined", "base", "amendments"),
    [
        ("MTech", 202107, "regulations-2019", ["notification-2020-10-26", *CIRCULARS]),
        ("MTech", 202507, "regulations-pg-2022", CIRCULARS),
        ("MTech", 201906, "mtech-2014", CIRCULARS),
        ("MTech", 201401, "mtech-2013", CIRCULARS),
        ("BTech", 202107, "regulations-2019", CIRCULARS),
        ("BTech", 202307, "regulations-2019", CIRCULARS),
        ("BTech", 202507, "regulations-2019", ["branch-change-2025", *CIRCULARS]),
        ("BTech", 202607, "regulations-2019", ["branch-change-2025", *CIRCULARS]),
        ("BTech", 201907, "regulations-2019", CIRCULARS),
        ("BTech", 201906, "btech-2014", CIRCULARS),
        ("BTech", 201307, "btech-2013", CIRCULARS),
        ("MSc", 201801, "msc-old", CIRCULARS),
        ("MSc", 202207, "regulations-pg-2022", CIRCULARS),
    ],
)
def test_a_student_gets_the_rules_of_the_joining_month(program, joined, base, amendments):
    assert rules_of(program, joined) == (base, amendments, [])


@pytest.mark.parametrize(
    ("joined", "base", "amendments"),
    [
        (201403, "phd-2013", CIRCULARS),
        (202206, "regulations-2019", ["notification-2020-10-26", *CIRCULARS]),
        (202207, "regulations-pg-2022", CIRCULARS),
        (202301, "regulations-pg-2022", CIRCULARS),
    ],
)
def test_a_phd_student_also_sees_the_circular_that_starts_next_semester(joined, base, amendments):
    assert rules_of("PhD", joined) == (base, amendments, ["circular-66"])
    in_force = (base, [*amendments, "circular-66"], [])
    assert rules_of("PhD", joined, today=date(2027, 1, 4)) == in_force


def test_an_amendment_does_not_apply_before_its_date():
    base, amendments, upcoming = rules_of("MTech", 202107, today=date(2024, 6, 30))
    assert (base, amendments) == ("regulations-2019", ["notification-2020-10-26"])
    assert upcoming == CIRCULARS


# No regulation names these programmes, so nobody is shown the rules of another one.
@pytest.mark.parametrize("program", ["MBA", "MDes", "BS", "PGD", "Other"])
@pytest.mark.parametrize("joined", [201307, 201907, 202207, 202507])
def test_a_programme_without_a_regulation_gets_none(program, joined):
    assert rules_of(program, joined)[0] is None


def test_the_title_of_the_branch_change_page_says_that_it_ends():
    title = next(entry.title for entry in REGISTER if entry.id == "branch-change-2025")
    assert "discontinued from Academic Year 2026-27" in title


# The title states the year, so a page with another year must fail the check of the quotes.
def test_the_quotes_of_the_branch_change_page_hold_the_year_it_ends():
    quotes = next(entry.quotes for entry in REGISTER if entry.id == "branch-change-2025")
    assert any("Discontinuation" in quote and "2026–27" in quote for quote in quotes)


# The calendar of next year is a new file. Only a quote without a year finds it, so that it waits
# for review instead of being shown to everyone.
def test_the_quotes_of_a_calendar_hold_no_year():
    quotes = [quote for entry in REGISTER if entry.doc_type == "calendar" for quote in entry.quotes]
    assert quotes
    assert not [quote for quote in quotes if "20" in quote]


# ---- The loader refuses a register with mistakes ----

ENTRY = """
- id: a
  sha256: {sha}
  doc_type: regulation
  title: Rules
  programs: [BTech]
  enrolled_from: 201907
  quotes: [For Students]
  source: https://iitj.ac.in/x
""".format(sha="a" * 64)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("sha256: " + "a" * 64, "sha256: abc"),
        ("sha256: " + "a" * 64, "page: iitj.ac.in/x\n  sha256: " + "a" * 64),
        ("  sha256: " + "a" * 64 + "\n", ""),
        ("[BTech]", "[B.Tech]"),
        ("201907", "201913"),
        ("201907", "201907\n  enrolled_to: 201906"),
        ("  programs: [BTech]\n", ""),
        ("  quotes: [For Students]\n", ""),
        ("[For Students]", "[]"),
        ("programs: [BTech]", "programs: [BTech]\n  mode: [executive]"),
        ("https://iitj.ac.in/x", "https://example.com/x"),
        ("title: Rules", "title: Rules\n  extra: 1"),
    ],
)
def test_a_mistake_in_the_register_is_refused(tmp_path, old, new):
    path = tmp_path / "rule_register.yaml"
    path.write_text(ENTRY, encoding="utf-8")
    assert len(load_rule_register(path)) == 1
    path.write_text(ENTRY.replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match="rule_register.yaml"):
        load_rule_register(path)


def test_a_document_is_listed_only_once(tmp_path):
    path = tmp_path / "rule_register.yaml"
    path.write_text(ENTRY + ENTRY.replace("id: a", "id: b"), encoding="utf-8")
    with pytest.raises(ValueError, match="twice"):
        load_rule_register(path)
