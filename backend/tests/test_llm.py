import asyncio

import pytest
from pydantic import BaseModel, Field

from app.llm import (
    FakeLLM,
    InvalidOutput,
    LLMTimeout,
    LLMClient,
    PermanentError,
    ProviderResponse,
    QuotaExhausted,
    RateLimiter,
    TransientError,
    TruncatedOutput,
)
from app.settings import Settings, TierLimits


class Answer(BaseModel):
    caption: str = Field(max_length=10)


def make_settings(prices: bool = True, max_concurrent: int = 3, rpd: int = 500) -> Settings:
    price_in, price_out = (0.10, 0.40) if prices else (None, None)
    return Settings(
        provider="fake",
        api_key="",
        smart=TierLimits("smart-model", rpm=1000, rpd=rpd, price_input_per_m=price_in, price_output_per_m=price_out,
                         timeout_seconds=420, max_timeout_retries=0),
        fast=TierLimits("fast-model", rpm=1000, rpd=rpd, price_input_per_m=price_in, price_output_per_m=price_out),
        reader_tier="fast",
        reader_numbers_tier="smart",
        lawyer_tier="fast",
        max_concurrent_calls=max_concurrent,
        force_fault="",
    )


class RecordingSleep:
    def __init__(self):
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


def make_client(script, **settings_kwargs) -> tuple[LLMClient, FakeLLM, RecordingSleep]:
    fake = FakeLLM(script)
    sleep = RecordingSleep()
    return LLMClient(make_settings(**settings_kwargs), fake, sleep=sleep), fake, sleep


def call(client: LLMClient, role: str = "director", tier: str = "fast"):
    return asyncio.run(client.call_json(role, tier, "system", "user prompt", Answer))


def test_valid_answer_is_parsed_and_traced():
    client, fake, _ = make_client([{"caption": "Delayed"}])
    assert call(client).caption == "Delayed"
    [entry] = client.trace.entries
    assert (entry.role, entry.model, entry.outcome) == ("director", "fast-model", "ok")
    assert (entry.input_tokens, entry.output_tokens) == (100, 50)
    assert fake.calls[0]["model"] == "fast-model"


def test_cost_is_estimated_from_prices():
    client, _, _ = make_client([{"caption": "ok"}])
    call(client)
    assert client.trace.entries[0].est_cost_usd == pytest.approx((100 * 0.10 + 50 * 0.40) / 1_000_000)


def test_cost_is_none_without_prices():
    client, _, _ = make_client([{"caption": "ok"}], prices=False)
    call(client)
    assert client.trace.entries[0].est_cost_usd is None
    assert client.trace.totals()["est_cost_usd"] is None


def test_invalid_json_is_reasked_once_with_the_error():
    client, fake, _ = make_client([{"caption": "x" * 20}, {"caption": "Short"}])
    assert call(client).caption == "Short"
    assert [e.outcome for e in client.trace.entries] == ["invalid", "ok"]
    reask = fake.calls[1]["user"]
    assert reask.startswith("user prompt")
    assert "caption" in reask and "10 characters" in reask


def test_not_json_at_all_is_reasked():
    client, _, _ = make_client(["Sure! Here is the JSON you asked for", {"caption": "ok"}])
    assert call(client).caption == "ok"


def test_invalid_twice_raises():
    client, fake, _ = make_client([{"caption": "x" * 20}, {"caption": "y" * 20}])
    with pytest.raises(InvalidOutput):
        call(client)
    assert len(fake.calls) == 2


def test_transient_errors_retry_with_growing_backoff():
    client, fake, sleep = make_client([TransientError("429"), TransientError("503"), {"caption": "ok"}])
    assert call(client).caption == "ok"
    assert len(fake.calls) == 3
    assert len(sleep.delays) == 2
    assert 2 <= sleep.delays[0] < 3
    assert 4 <= sleep.delays[1] < 5
    assert [e.outcome for e in client.trace.entries] == ["transient", "transient", "ok"]


def test_transient_errors_give_up_after_three_retries():
    client, fake, _ = make_client([TransientError("429")] * 4)
    with pytest.raises(TransientError):
        call(client)
    assert len(fake.calls) == 4


def test_permanent_error_fails_fast():
    client, fake, sleep = make_client([PermanentError("401 bad key"), {"caption": "never used"}])
    with pytest.raises(PermanentError):
        call(client)
    assert len(fake.calls) == 1
    assert sleep.delays == []


def test_truncated_output_is_not_reasked():
    truncated = ProviderResponse(text='{"caption": "Del', input_tokens=10, output_tokens=8000, finish_reason="max_tokens")
    client, fake, _ = make_client([truncated, {"caption": "never used"}])
    with pytest.raises(TruncatedOutput):
        call(client)
    assert len(fake.calls) == 1
    assert client.trace.entries[0].outcome == "truncated"


def test_daily_quota_stops_before_calling_the_provider():
    client, fake, _ = make_client([{"caption": "one"}, {"caption": "two"}], rpd=1)

    async def two_calls():
        await client.call_json("director", "fast", "system", "user prompt", Answer)
        await client.call_json("director", "fast", "system", "user prompt", Answer)

    with pytest.raises(QuotaExhausted):
        asyncio.run(two_calls())
    assert len(fake.calls) == 1
    assert client.trace.entries[-1].outcome == "quota"


def test_trace_totals_by_role():
    client, _, _ = make_client([{"caption": "a"}, {"caption": "b"}, {"caption": "c"}])
    call(client, role="advocate")
    call(client, role="insurer")
    call(client, role="advocate")
    by_role = client.trace.by_role()
    assert by_role["advocate"]["calls"] == 2
    assert by_role["insurer"]["input_tokens"] == 100


def test_concurrency_is_capped():
    fake = FakeLLM([{"caption": str(i)} for i in range(8)], delay=0.02)
    client = LLMClient(make_settings(max_concurrent=3), fake)

    async def run_all():
        await asyncio.gather(*(client.call_json("advocate", "fast", "s", "u", Answer) for _ in range(8)))

    asyncio.run(run_all())
    assert fake.max_active == 3


def test_rate_limiter_waits_when_the_minute_is_full():
    now = [0.0]
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(rpm=2, rpd=100, clock=lambda: now[0], sleep=fake_sleep)

    async def run():
        await limiter.acquire()
        now[0] += 10
        await limiter.acquire()
        await limiter.acquire()

    asyncio.run(run())
    assert waits == [50]
    assert limiter.used_today == 3


def test_smart_timeout_is_not_retried_on_smart_but_falls_back_to_fast():
    client, fake, _ = make_client([LLMTimeout("slow"), {"caption": "backup"}])
    assert call(client, tier="smart").caption == "backup"
    assert [c["model"] for c in fake.calls] == ["smart-model", "fast-model"]
    assert client.fallbacks == ["director"]


def test_overloaded_smart_model_falls_back_to_fast_after_its_retries():
    client, fake, _ = make_client([TransientError("503")] * 4 + [{"caption": "backup"}])
    assert call(client, tier="smart").caption == "backup"
    assert [c["model"] for c in fake.calls] == ["smart-model"] * 4 + ["fast-model"]


def test_when_the_backup_is_also_down_the_error_surfaces():
    client, _, _ = make_client([TransientError("503")] * 8)
    with pytest.raises(TransientError):
        call(client, tier="smart")


def test_fast_timeout_is_retried_like_other_transient_errors():
    client, fake, _ = make_client([LLMTimeout("slow"), LLMTimeout("slow"), {"caption": "ok"}])
    assert call(client, tier="fast").caption == "ok"
    assert len(fake.calls) == 3


def test_smart_rate_limit_still_gets_full_retries():
    client, fake, _ = make_client([TransientError("429")] * 3 + [{"caption": "ok"}])
    assert call(client, tier="smart").caption == "ok"
    assert len(fake.calls) == 4


def test_each_tier_uses_its_own_timeout():
    seen = []

    class TimeoutSpy(FakeLLM):
        async def generate(self, model, system, user, json_schema, timeout):
            seen.append((model, timeout))
            return await super().generate(model, system, user, json_schema, timeout)

    client = LLMClient(make_settings(), TimeoutSpy([{"caption": "a"}, {"caption": "b"}]))
    asyncio.run(client.call_json("r", "smart", "s", "u", Answer))
    asyncio.run(client.call_json("r", "fast", "s", "u", Answer))
    assert seen == [("smart-model", 420), ("fast-model", 120)]


def test_two_clients_in_one_server_share_the_per_minute_limit():
    import dataclasses

    settings = make_settings()
    settings = dataclasses.replace(settings, fast=dataclasses.replace(settings.fast, rpm=2))
    sleeps: list[float] = []

    async def record_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        raise asyncio.CancelledError  # stop as soon as a client has to wait

    async def run():
        first = LLMClient(settings, FakeLLM([{"caption": "a"}, {"caption": "b"}]))
        second = LLMClient(settings, FakeLLM([{"caption": "c"}]))
        await first.call_json("r", "fast", "s", "u", Answer)
        await first.call_json("r", "fast", "s", "u", Answer)
        from app.llm import shared_limiter
        limiter = shared_limiter("fast-model", 2, 500)
        limiter._sleep = record_sleep
        with pytest.raises(asyncio.CancelledError):
            await second.call_json("r", "fast", "s", "u", Answer)

    asyncio.run(run())
    assert len(sleeps) == 1


def test_retry_messages_say_what_is_happening():
    from app.llm import LLMTimeout, TransientError, retry_message

    assert retry_message(LLMTimeout("slow")) == "Gemini is slow to answer, retrying…"
    assert retry_message(TransientError("HTTP 429: quota")) == "Gemini's rate limit was reached, retrying…"
    assert retry_message(TransientError("HTTP 503: high demand")) == "Gemini is busy right now, retrying…"
