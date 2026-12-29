"""The log says where the time of each answer went, stage by stage (NFR2)."""

GOOD = "You need 75% attendance [1]."


def test_each_stage_of_an_answer_is_timed(ask, replies, found, remembered) -> None:
    replies(GOOD)

    ask("What is the minimum attendance for students?")

    times = remembered.exchanges[-1].latency_ms
    assert set(times) == {"understand", "cache", "retrieve", "prepare", "answer"}
    assert all(isinstance(value, int) and value >= 0 for value in times.values())
    assert times["prepare"] >= times["retrieve"]
