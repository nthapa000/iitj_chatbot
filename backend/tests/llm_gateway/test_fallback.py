"""A second provider, a circuit breaker and a daily spend limit around the chat model (PR 5.2.4)."""

import pytest

from app.llm_gateway import budget, gateway
from app.llm_gateway.breaker import Breaker
from app.llm_gateway.models import ChatMessage
from app.llm_gateway.providers import DownProvider, FakeProvider
from app.llm_gateway.public import complete, keep_spend_apart
from app.shared.public import AppError, ErrorCode

MESSAGES = [ChatMessage(role="user", content="Minimum attendance?")]


class Counted(DownProvider):
    """A provider that is down and remembers how often it was asked."""

    def __init__(self) -> None:
        self.asked = 0

    async def complete(self, messages, model, max_tokens):
        self.asked += 1
        return await super().complete(messages, model, max_tokens)


class Paid(FakeProvider):
    """Stands in for a real provider: its calls count against the daily budget."""

    name = "paid"


class Money:
    """The Redis commands the budget uses; CI has no Redis."""

    def __init__(self) -> None:
        self.data: dict = {}
        self.ttl: dict = {}

    async def get(self, key):
        return self.data.get(key)

    async def incrbyfloat(self, key, amount):
        self.data[key] = float(self.data.get(key, 0)) + amount

    async def expire(self, key, seconds):
        self.ttl[key] = seconds


@pytest.fixture
def money(monkeypatch) -> Money:
    redis = Money()
    monkeypatch.setattr(budget, "get_redis", lambda: redis)
    return redis


@pytest.fixture
def providers(monkeypatch):
    def _providers(primary, spare=None) -> None:
        monkeypatch.setitem(gateway.PROVIDERS, "main", lambda: primary)
        monkeypatch.setenv("LLM_PROVIDER", "main")
        if spare:
            monkeypatch.setitem(gateway.PROVIDERS, "spare", lambda: spare)
            monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "spare")

    return _providers


async def test_the_fallback_answers_when_the_main_provider_cannot(providers) -> None:
    providers(DownProvider(), FakeProvider(["from the spare [1]"]))

    reply = await complete(MESSAGES)

    assert (reply.text, reply.model) == ("from the spare [1]", "fake-fallback")


# "fake" is the default of LLM_FALLBACK_PROVIDER and means that there is none.
async def test_without_a_fallback_a_dead_provider_is_an_error(providers) -> None:
    providers(DownProvider())

    with pytest.raises(AppError) as error:
        await complete(MESSAGES)

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


async def test_after_repeated_failures_the_main_provider_is_left_alone(providers) -> None:
    down = Counted()
    providers(down, FakeProvider(["spare"]))

    for _ in range(8):
        await complete(MESSAGES)

    assert down.asked == 4


# Opens at half failed within 30 s, lets one call try after 30 s more.
def test_the_breaker_opens_and_closes_by_the_clock() -> None:
    now = [0.0]
    breaker = Breaker(clock=lambda: now[0])
    for ok in (True, True, False):
        breaker.record(ok)
    assert breaker.allows()

    breaker.record(False)
    assert not breaker.allows()

    now[0] = 29.0
    assert not breaker.allows()
    now[0] = 31.0
    assert breaker.allows() and not breaker.allows()
    breaker.record(False)
    now[0] = 59.0
    assert not breaker.allows()

    now[0] = 62.0
    assert breaker.allows()
    breaker.record(True)
    assert breaker.allows() and breaker.allows()


def test_old_failures_are_forgotten() -> None:
    now = [0.0]
    breaker = Breaker(clock=lambda: now[0])
    for _ in range(3):
        breaker.record(False)
    now[0] = 40.0
    breaker.record(False)

    assert breaker.allows()


async def test_the_days_budget_stops_further_calls(providers, money, monkeypatch) -> None:
    paid = Paid(["answer"])
    providers(paid)
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "0.0000001")

    await complete(MESSAGES)
    with pytest.raises(AppError) as error:
        await complete(MESSAGES)

    assert error.value.code == ErrorCode.BUDGET_EXCEEDED and len(paid.calls) == 1
    (key,) = money.data
    assert key.startswith("llm:spend:") and money.ttl[key] > 24 * 3600


async def test_the_fake_provider_costs_nothing(money) -> None:
    await complete(MESSAGES)

    assert money.data == {}


# Without Redis the process still counts what it spent itself.
async def test_the_budget_holds_without_redis(providers, monkeypatch) -> None:
    class Down(Money):
        async def get(self, key):
            raise OSError("down")

        async def incrbyfloat(self, key, amount):
            raise OSError("down")

    monkeypatch.setattr(budget, "get_redis", lambda: Down())
    providers(Paid(["answer"]))
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "0.0000001")

    await complete(MESSAGES)
    with pytest.raises(AppError):
        await complete(MESSAGES)


# Rewriting and answering use different models: one failing must not silence the other.
async def test_a_failing_small_model_does_not_stop_the_answer_model(providers) -> None:
    class SmallDown(FakeProvider):
        async def complete(self, messages, model, max_tokens):
            if model == gateway.model_for("small"):
                return await DownProvider().complete(messages, model, max_tokens)
            return await super().complete(messages, model, max_tokens)

    providers(SmallDown(["answer"]))

    for _ in range(4):
        with pytest.raises(AppError):
            await complete(MESSAGES, tier="small")
        assert (await complete(MESSAGES)).text == "answer"


# A call that times out takes about 16 s, so a window of 30 s never holds four of them.
def test_the_breaker_opens_after_failures_in_a_row_however_far_apart() -> None:
    now = [0.0]
    breaker = Breaker(clock=lambda: now[0])
    for _ in range(5):
        assert breaker.allows()
        breaker.record(False)
        now[0] += 16.0

    assert not breaker.allows()


def test_a_success_ends_the_run_of_failures() -> None:
    now = [0.0]
    breaker = Breaker(clock=lambda: now[0])
    for ok in (False, False, False, False, True, False, False, False, False):
        breaker.record(ok)
        now[0] += 40.0

    assert breaker.allows()


# The judge has its own provider setting, so that it can differ from the model it judges.
async def test_the_judge_uses_its_own_provider_and_no_fallback(providers, monkeypatch) -> None:
    providers(DownProvider(), FakeProvider(["from the spare"]))
    monkeypatch.setitem(gateway.PROVIDERS, "judge", lambda: FakeProvider(["verdict"]))
    monkeypatch.setenv("EVAL_JUDGE_PROVIDER", "judge")

    reply = await complete(MESSAGES, tier="judge")

    assert (reply.text, reply.model) == ("verdict", "fake-judge")


# An eval run spends from its own counter, so it cannot use up the students' day (D-091).
async def test_spend_can_be_counted_apart(money, monkeypatch) -> None:
    monkeypatch.setattr(budget, "ledger", budget.ledger)
    students = budget.day_key()

    keep_spend_apart("eval")

    assert budget.day_key() != students and "eval" in budget.day_key()
