"""Rate limits and the daily token budget: who may ask how often (PR 6.1.4)."""

from types import SimpleNamespace

import pytest

from app.identity import limits
from app.identity.public import User, check_lookups
from app.shared.public import AppError, ErrorCode


class Counter:
    """The Redis commands the limits use, counting as one server for every instance."""

    def __init__(self) -> None:
        self.stored: dict[str, int] = {}
        self.expiry: dict[str, int] = {}

    async def incrby(self, key: str, amount: int) -> int:
        self.stored[key] = self.stored.get(key, 0) + amount
        return self.stored[key]

    async def expire(self, key: str, seconds: int) -> None:
        self.expiry[key] = seconds


@pytest.fixture
def redis(monkeypatch) -> Counter:
    counter = Counter()
    monkeypatch.setattr(limits, "get_redis", lambda: counter)
    return counter


@pytest.fixture
def clock(monkeypatch) -> SimpleNamespace:
    now = SimpleNamespace(seconds=1_800_000_000.0)
    monkeypatch.setattr(limits.time, "time", lambda: now.seconds)
    return now


async def ask(times: int, who: str = "ip:a", signed_in: bool = False) -> None:
    for _ in range(times):
        await limits.check_rate(who, signed_in)


async def test_the_sixth_guest_question_in_a_minute_is_refused(redis, clock) -> None:
    await ask(5)

    with pytest.raises(AppError) as refused:
        await ask(1)

    wait = int(refused.value.headers["Retry-After"])
    assert refused.value.code == ErrorCode.RATE_LIMITED and 0 < wait <= 60
    clock.seconds += wait
    await ask(5)


async def test_a_signed_in_student_may_ask_twenty_a_minute(redis, clock) -> None:
    await ask(20, "u:1", signed_in=True)

    with pytest.raises(AppError):
        await ask(1, "u:1", signed_in=True)
    await ask(1, "u:2", signed_in=True)


async def test_the_day_has_its_own_limit_for_guests_too(redis, clock, monkeypatch) -> None:
    monkeypatch.setenv("USER_RATE_PER_DAY", "7")
    await ask(5)
    clock.seconds += 60

    with pytest.raises(AppError) as refused:
        await ask(3)

    assert int(refused.value.headers["Retry-After"]) > 60


async def test_every_counter_expires_and_starts_with_rl(redis, clock) -> None:
    await ask(1)

    assert redis.stored and set(redis.stored) == set(redis.expiry)
    assert all(key.startswith("rl:ip:a:") for key in redis.stored)


async def test_without_redis_the_limit_still_holds(monkeypatch, clock) -> None:
    def broken():
        raise ConnectionError("no redis")

    monkeypatch.setattr(limits, "get_redis", broken)
    await ask(5)

    with pytest.raises(AppError):
        await ask(1)


async def test_the_days_tokens_run_out(redis, clock, monkeypatch) -> None:
    monkeypatch.setenv("LLM_USER_DAILY_TOKENS", "1000")
    await limits.check_tokens("u:1")
    await limits.add_tokens("u:1", 1000)

    with pytest.raises(AppError) as refused:
        await limits.check_tokens("u:1")

    assert refused.value.code == ErrorCode.BUDGET_EXCEEDED
    assert "Retry-After" in refused.value.headers
    await limits.check_tokens("u:2")


def request_from(host: str, forwarded: str = "") -> SimpleNamespace:
    headers = {"x-forwarded-for": forwarded} if forwarded else {}
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=host))


# Off Vercel anyone could write the header and dodge the limit.
def test_the_address_header_is_believed_only_behind_vercel(monkeypatch) -> None:
    direct = limits.caller(None, request_from("10.0.0.1", "1.2.3.4"))
    assert direct == limits.caller(None, request_from("10.0.0.1"))

    for name in ("JWT_SECRET", "SCHEDULE_SECRET"):  # Vercel refuses the dev defaults
        monkeypatch.setenv(name, "placeholder")
    monkeypatch.setenv("VERCEL_ENV", "production")
    behind = limits.caller(None, request_from("10.0.0.1", "1.2.3.4, 10.0.0.9"))

    assert behind == limits.caller(None, request_from("10.0.0.2", "1.2.3.4"))
    assert behind != direct and "1.2.3.4" not in behind


def test_a_signed_in_student_is_counted_as_themselves() -> None:
    assert limits.caller(User("u_1"), request_from("10.0.0.1")) == "u:u_1"


async def lookups(times: int, user: User | None, host: str = "10.0.0.1") -> None:
    for _ in range(times):
        await check_lookups(user, request_from(host))


async def test_ten_lookups_an_hour_then_a_wait(redis, clock) -> None:
    await lookups(10, None)

    with pytest.raises(AppError) as refused:
        await lookups(1, None)

    assert refused.value.code == ErrorCode.RATE_LIMITED
    assert 0 < int(refused.value.headers["Retry-After"]) <= 3600
    await lookups(1, None, "10.0.0.2")


async def test_a_new_address_does_not_give_a_student_more_lookups(redis, clock) -> None:
    await lookups(10, User("u_1"))

    with pytest.raises(AppError):
        await lookups(1, User("u_1"), "10.0.0.2")


async def test_many_accounts_on_one_address_share_a_ceiling(redis, clock, monkeypatch) -> None:
    monkeypatch.setenv("LOOKUP_ADDRESS_RATE_PER_DAY", "3")
    for number in range(3):
        await lookups(1, User(f"u_{number}"))

    with pytest.raises(AppError):
        await lookups(1, User("u_9"))
