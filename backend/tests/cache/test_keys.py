"""What makes two questions share a cached answer, and what keeps them apart (PR 7.1)."""

from app.cache.public import cache_key, normalised, read, write

PARTS = {"question": "what is the fee?", "lang": "en", "cohort": "MTech|regular|202507"}


def test_case_spacing_and_the_closing_mark_do_not_matter() -> None:
    assert normalised("  What IS the   fee ?? ") == normalised("what is the fee")


def test_each_part_keeps_answers_apart() -> None:
    first = cache_key("exact", **PARTS)

    assert cache_key("exact", **PARTS) == first and first.startswith("cache:exact:")
    for name, other in (("lang", "hi"), ("cohort", "PhD|regular|202507"), ("question", "x")):
        assert cache_key("exact", **(PARTS | {name: other})) != first


def test_the_question_is_not_readable_in_the_key() -> None:
    assert "fee" not in cache_key("exact", **PARTS)


async def test_what_is_written_is_read_back() -> None:
    await write("cache:exact:a", {"text": "नमस्ते"})

    assert await read("cache:exact:a") == {"text": "नमस्ते"}
    assert await read("cache:exact:b") is None


async def test_a_cache_that_cannot_be_reached_is_only_a_miss(monkeypatch) -> None:
    def broken():
        raise ConnectionError("no redis")

    monkeypatch.setattr("app.cache.store.get_redis", broken)

    await write("cache:exact:a", {"text": "x"})
    assert await read("cache:exact:a") is None
