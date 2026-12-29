"""`scripts/eval.py`: nothing paid starts before the run is allowed to (PR 5.4)."""

import argparse

import pytest

from scripts import eval as command


def test_all_suites_ask_for_paid_before_any_of_them_starts(monkeypatch) -> None:
    started = []

    async def retrieval(arguments):
        started.append("retrieval")
        return 0

    monkeypatch.setattr(command, "main_retrieval", retrieval)
    monkeypatch.setenv("EMBED_PROVIDER", "openai_compat")
    arguments = argparse.Namespace(
        suite="all", split="dev", drafts=True, paid=False, allow_test=False, baseline=False
    )

    with pytest.raises(SystemExit, match="paid=1"):
        command.main(arguments)
    assert started == []
