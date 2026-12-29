"""The golden files: splits, duplicates, order and personal data (PR 3.1.1 and 3.1.4)."""

import json

import pytest
from golden_cases import case

from evals import dataset
from evals.dataset import check_cases, load_cases, save_cases, split_of
from evals.schema import GoldenCase


def write(folder, name: str, *cases: dict) -> None:
    lines = "".join(json.dumps(item) + "\n" for item in cases)
    (folder / f"{name}.jsonl").write_text(lines, encoding="utf-8")


def parsed(**changes) -> GoldenCase:
    return GoldenCase(**case(**changes))


# The split comes from the id alone, so it never moves (EVALS section 5).
def test_the_split_of_a_case_is_fixed_and_about_a_third_is_test() -> None:
    splits = [split_of(f"fees-{number:04d}") for number in range(1000)]
    assert splits == [split_of(f"fees-{number:04d}") for number in range(1000)]
    assert 250 < splits.count("test") < 350


def test_saved_cases_come_back_sorted_by_id(tmp_path) -> None:
    save_cases(tmp_path, "fees", [parsed(case_id="fees-0002", question="Mess fee?"), parsed()])

    cases, problems = load_cases(tmp_path)

    assert [item.case_id for item in cases] == ["fees-0001", "fees-0002"]
    assert problems == []


def test_a_bad_line_an_unsorted_file_and_a_wrong_file_are_reported(tmp_path) -> None:
    write(tmp_path, "fees", case(case_id="fees-0002"), case(), {"case_id": "x"})
    write(tmp_path, "rules", case(case_id="fees-0003"))

    cases, problems = load_cases(tmp_path)

    found = "\n".join(problems)
    assert "fees.jsonl:3" in found and "not sorted" in found and "rules.jsonl:1" in found
    assert len(cases) == 3


def test_the_same_id_or_the_same_question_twice_is_reported() -> None:
    cases = [
        parsed(),
        parsed(),
        parsed(case_id="fees-0002", question="what is the HOSTEL fee for M.Tech?"),
    ]

    problems = check_cases(cases)

    assert any("twice" in problem for problem in problems)
    assert any("same question as fees-0001" in problem for problem in problems)


# The repository is public: no real student's number or address may get into the golden set.
def test_personal_data_is_reported() -> None:
    real = parsed(question="Is M21CS014 registered?")
    invented = parsed(case_id="fees-0002", question="Is M21CS999 registered?")
    quoted = parsed(
        case_id="fees-0003",
        question="Who to call?",
        gold_spans=[{"version_id": "doc_a-1", "quote": "call rahul.kumar@gmail.com today"}],
    )

    problems = check_cases([real, invented, quoted])

    assert [problem.split(":")[0] for problem in problems] == ["fees-0001", "fees-0003"]


# "999" somewhere in a sentence does not make the number next to it invented.
def test_a_999_elsewhere_does_not_excuse_a_real_number() -> None:
    phone = parsed(question="My mobile is 9829999123, when is the fee due?")
    roll = parsed(case_id="fees-0002", question="I am B22CS045 and paid 999 rupees, is it due?")

    problems = check_cases([phone, roll])

    assert [problem.split(":")[0] for problem in problems] == ["fees-0001", "fees-0002"]


# A save that is stopped half way must not cost the decisions already made.
def test_a_save_that_fails_leaves_the_old_file(tmp_path, monkeypatch) -> None:
    save_cases(tmp_path, "fees", [parsed()])
    before = (tmp_path / "fees.jsonl").read_text(encoding="utf-8")

    def stopped(source, target):
        raise KeyboardInterrupt

    monkeypatch.setattr(dataset.os, "replace", stopped)
    with pytest.raises(KeyboardInterrupt):
        save_cases(tmp_path, "fees", [])

    assert (tmp_path / "fees.jsonl").read_text(encoding="utf-8") == before
