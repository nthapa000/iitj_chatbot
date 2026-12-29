"""The chat memory: last four exchanges and a rolling summary (PR 5.1.4)."""

import pytest
from redis.exceptions import ConnectionError as RedisDown

from app.llm_gateway import gateway
from app.memory.public import Memory, Turn, append, forget, keep_summary, load


class FakeRedis:
    """The few commands the memory uses; CI has no Redis."""

    def __init__(self) -> None:
        self.data: dict = {}
        self.ttl: dict = {}

    async def rpush(self, key, value):
        self.data.setdefault(key, []).append(value)

    async def ltrim(self, key, start, end):
        self.data[key] = self.data[key][start:]

    async def lrange(self, key, start, end):
        return list(self.data.get(key, []))

    async def incr(self, key):
        self.data[key] = int(self.data.get(key, 0)) + 1
        return self.data[key]

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key], self.ttl[key] = value, ex

    async def expire(self, key, seconds):
        self.ttl[key] = seconds

    async def exists(self, *keys):
        return sum(key in self.data for key in keys)

    async def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)

    def pipeline(self, transaction=True):
        return FakePipeline(self)


class FakePipeline:
    """Queues the commands and runs them together, as one round trip."""

    def __init__(self, redis: FakeRedis) -> None:
        self.redis, self.queued = redis, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args) -> None:
        return None

    def __getattr__(self, name: str):
        def queue(*args, **kwargs):
            self.queued.append((getattr(self.redis, name), args, kwargs))
            return self

        return queue

    async def execute(self) -> list:
        return [await command(*args, **kwargs) for command, args, kwargs in self.queued]


@pytest.fixture
def redis(monkeypatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr("app.memory.store.get_redis", lambda: fake)
    return fake


def summaries(*texts: str):
    provider = gateway.get_provider("fake")
    provider.replies = list(texts)
    return provider


async def test_only_the_last_four_exchanges_are_kept_for_two_hours(redis) -> None:
    summaries("They asked about fees.")
    for number in range(1, 7):
        await append("c_1", f"question {number}", f"answer {number}")

    memory = await load("c_1")

    assert [turn.question for turn in memory.turns] == [f"question {n}" for n in range(3, 7)]
    assert set(redis.ttl.values()) == {7200}


async def test_no_summary_is_written_when_no_model_may_be_asked(redis) -> None:
    provider = summaries("never written")

    for number in range(4):
        await append("c_9", f"question {number}", "answer", may_summarise=False)

    assert provider.calls == [] and len((await load("c_9")).turns) == 4


async def test_every_fourth_exchange_updates_the_summary(redis) -> None:
    provider = summaries("first summary", "second summary")
    for number in range(1, 9):
        await append("c_1", f"question {number}", f"answer {number}")

    assert (await load("c_1")).summary == "second summary"
    assert len(provider.calls) == 2
    assert "first summary" in provider.calls[-1][-1].content


async def test_personal_data_is_masked_before_it_is_stored(redis) -> None:
    await append("c_1", "my roll number is B21CS999", "call 9876543210")

    stored = str(redis.data)

    assert "B21CS999" not in stored and "9876543210" not in stored


async def test_an_unknown_conversation_has_no_memory(redis) -> None:
    assert await load("c_nobody") == Memory([], "")


async def test_a_dead_model_keeps_the_old_summary(redis, monkeypatch) -> None:
    summaries("kept")
    for number in range(1, 5):
        await append("c_1", f"question {number}", "answer")
    monkeypatch.setenv("LLM_PROVIDER", "down")
    gateway.get_settings.cache_clear()
    for number in range(5, 9):
        await append("c_1", f"question {number}", "answer")

    assert (await load("c_1")).summary == "kept"


# The chat must go on without its memory.
async def test_redis_being_down_means_no_memory_and_no_error(monkeypatch) -> None:
    def down():
        class Down(FakeRedis):
            async def lrange(self, *args):
                raise RedisDown("down")

            async def rpush(self, *args):
                raise RedisDown("down")

            async def get(self, *args):
                raise RedisDown("down")

        return Down()

    monkeypatch.setattr("app.memory.store.get_redis", down)

    await append("c_1", "question", "answer")

    assert await load("c_1") == Memory([], "")
    assert Turn("q", "a").answer == "a"


@pytest.mark.parametrize("stored", ["garbage", '{"question": "a"}', "[1]"])
async def test_stored_data_of_another_shape_means_no_memory(redis, stored: str) -> None:
    redis.data["mem:c_1"] = [stored]

    assert await load("c_1") == Memory([], "")


# A summary written from nothing would replace a good one with invented text.
async def test_no_summary_is_written_when_the_turns_cannot_be_read(redis, monkeypatch) -> None:
    provider = summaries("invented")
    redis.data["mem:c_1:summary"] = "good"

    async def unreadable(conversation_id):
        return Memory([], "")

    monkeypatch.setattr("app.memory.store.load", unreadable)
    for number in range(1, 5):
        await append("c_1", f"question {number}", "answer")

    assert provider.calls == [] and redis.data["mem:c_1:summary"] == "good"


# What is left of a forgotten conversation: the mark that it is gone, and none of its words.
def kept_of(redis, conversation_id: str) -> list[str]:
    return [key for key in redis.data if key.startswith(f"mem:{conversation_id}")]


async def test_forgetting_a_conversation_removes_every_key(redis) -> None:
    await append("c1", "q", "a")
    await keep_summary("c1", "a summary")

    await forget("c1")

    assert kept_of(redis, "c1") == ["mem:c1:gone"]


async def test_an_answer_finishing_after_the_delete_is_not_remembered(redis) -> None:
    await forget("c1")

    await append("c1", "q", "a")
    await keep_summary("c1", "a summary")

    assert kept_of(redis, "c1") == ["mem:c1:gone"]


async def test_a_summary_finishing_after_the_delete_is_not_kept(redis, monkeypatch) -> None:
    async def deleted_meanwhile(previous, turns):
        await forget("c_1")
        return "what was said"

    monkeypatch.setattr("app.memory.store.summarise", deleted_meanwhile)
    for number in range(1, 5):
        await append("c_1", f"question {number}", "answer")

    assert kept_of(redis, "c_1") == ["mem:c_1:gone"]
