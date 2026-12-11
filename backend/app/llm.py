"""The single entry point for every LLM call: rate limits, retries, validation, re-ask and tracing."""

import asyncio
import json
import random
import time
import weakref
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.settings import Settings, Tier, TierLimits

T = TypeVar("T", bound=BaseModel)
FinishReason = Literal["stop", "max_tokens", "blocked", "other"]

MAX_TRANSIENT_RETRIES = 3
BACKOFF_BASE_SECONDS = 2.0
MAX_REASKS = 1


# Errors


class LLMError(Exception):
    """Base class for LLM failures. `user_message` is safe to show in the UI."""

    user_message = "The AI service had a problem."


class TransientError(LLMError):
    """Worth retrying: rate limit, server error or timeout."""

    user_message = "The AI service is busy. Retrying…"


OVERLOADED_MESSAGE = (
    "Gemini is overloaded right now (not your fault). Try again in a minute, or watch the recorded sample."
)


class LLMTimeout(TransientError):
    """The model took longer than the tier's timeout. Retried less than other transient errors."""

    user_message = "The AI is taking too long. Retrying…"


class PermanentError(LLMError):
    """Not worth retrying: bad key, unknown model, bad request."""

    user_message = "The AI service rejected the request. Check the API key and model names."


class QuotaExhausted(LLMError):
    user_message = "Today's free AI quota is used up. Watch the recorded sample instead, or try after 4 pm."


class TruncatedOutput(LLMError):
    user_message = "The AI's answer was too long and got cut off."


class InvalidOutput(LLMError):
    user_message = "The AI's answer didn't match the expected format, even after a retry."

    def __init__(self, message: str, last_text: str = ""):
        super().__init__(message)
        # The model's final answer, so a caller can still use the parts of it that are valid.
        self.last_text = last_text


# Provider interface


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    input_tokens: int
    output_tokens: int
    finish_reason: FinishReason


class Provider(Protocol):
    async def generate(
        self, model: str, system: str, user: str, json_schema: dict, timeout: float
    ) -> ProviderResponse: ...


# Tracing


@dataclass
class TraceEntry:
    role: str
    model: str
    attempt: int
    outcome: Literal["ok", "invalid", "truncated", "transient", "permanent", "quota"]
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    est_cost_usd: float | None = None
    error: str = ""


@dataclass
class Trace:
    entries: list[TraceEntry] = field(default_factory=list)

    def add(self, entry: TraceEntry) -> None:
        self.entries.append(entry)

    def totals(self) -> dict:
        costs = [e.est_cost_usd for e in self.entries if e.est_cost_usd is not None]
        return {
            "calls": len(self.entries),
            "input_tokens": sum(e.input_tokens for e in self.entries),
            "output_tokens": sum(e.output_tokens for e in self.entries),
            "latency_ms": sum(e.latency_ms for e in self.entries),
            "est_cost_usd": round(sum(costs), 6) if costs else None,
            "models": sorted({e.model for e in self.entries}),
        }

    def by_role(self) -> dict[str, dict]:
        roles: dict[str, Trace] = {}
        for entry in self.entries:
            roles.setdefault(entry.role, Trace()).add(entry)
        return {role: trace.totals() for role, trace in roles.items()}

    def to_json(self) -> list[dict]:
        return [asdict(e) for e in self.entries]


def estimate_cost(limits: TierLimits, input_tokens: int, output_tokens: int) -> float | None:
    if limits.price_input_per_m is None or limits.price_output_per_m is None:
        return None
    return (input_tokens * limits.price_input_per_m + output_tokens * limits.price_output_per_m) / 1_000_000


# Rate limiting


class RateLimiter:
    """Allows at most `rpm` calls in any 60-second window and `rpd` calls per process run."""

    def __init__(
        self,
        rpm: int,
        rpd: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.rpm = rpm
        self.rpd = rpd
        self.used_today = 0
        self._clock = clock
        self._sleep = sleep
        self._recent: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            if self.used_today >= self.rpd:
                raise QuotaExhausted(f"daily limit of {self.rpd} requests reached")
            while True:
                now = self._clock()
                while self._recent and now - self._recent[0] >= 60:
                    self._recent.popleft()
                if len(self._recent) < self.rpm:
                    break
                await self._sleep(60 - (now - self._recent[0]))
            self._recent.append(self._clock())
            self.used_today += 1


_SHARED_LIMITERS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, RateLimiter]]" = (
    weakref.WeakKeyDictionary()
)


def shared_limiter(model: str, rpm: int, rpd: int) -> RateLimiter:
    """One limiter per model for the whole server, so two runs at once share the provider's per-minute quota.

    Limiters are kept per event loop because asyncio locks belong to one loop: the server has one
    loop (so all its runs share), while each test's asyncio.run() starts fresh.
    """
    by_model = _SHARED_LIMITERS.setdefault(asyncio.get_running_loop(), {})
    if model not in by_model:
        by_model[model] = RateLimiter(rpm, rpd)
    return by_model[model]


# Client


class LLMClient:
    def __init__(
        self,
        settings: Settings,
        provider: Provider,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        limiters: dict[Tier, RateLimiter] | None = None,
    ):
        self.settings = settings
        self.provider = provider
        self.trace = Trace()
        self.fallbacks: list[str] = []  # roles that switched to the fast model because the smart one was overloaded
        # Called as on_retry(role, message) before each transient retry, so the UI can say "Retrying…".
        self.on_retry: Callable[[str, str], Awaitable[None]] | None = None
        self._sleep = sleep
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_calls)
        self._limiters = limiters

    def _limiter(self, tier: Tier) -> RateLimiter:
        """The given limiter, or the one shared by every client calling this model (see shared_limiter)."""
        if self._limiters is not None:
            return self._limiters[tier]
        limits = self.settings.limits(tier)
        return shared_limiter(limits.model, limits.rpm, limits.rpd)

    async def call_json(self, role: str, tier: Tier, system: str, user: str, schema: type[T]) -> T:
        """Return a validated `schema` object, re-asking once if the model's JSON is invalid.

        If the smart model is still overloaded after its retries, the call switches once to the
        fast model (D22) and the role is recorded in `fallbacks`, so the result can be labelled.
        """
        try:
            return await self._call_json(role, tier, system, user, schema)
        except TransientError:
            if tier != "smart":
                raise
            self.fallbacks.append(role)
            return await self._call_json(role, "fast", system, user, schema)

    async def _call_json(self, role: str, tier: Tier, system: str, user: str, schema: type[T]) -> T:
        limits = self.settings.limits(tier)
        json_schema = schema.model_json_schema()
        prompt = user
        last_text = ""
        for attempt in range(1, MAX_REASKS + 2):
            response, latency_ms = await self._send(role, tier, limits, system, prompt, json_schema)
            entry = TraceEntry(
                role=role,
                model=limits.model,
                attempt=attempt,
                outcome="ok",
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=latency_ms,
                est_cost_usd=estimate_cost(limits, response.input_tokens, response.output_tokens),
            )
            if response.finish_reason == "max_tokens":
                entry.outcome = "truncated"
                self.trace.add(entry)
                raise TruncatedOutput(f"{role}: output hit the model's length limit")
            last_text = response.text
            try:
                result = schema.model_validate_json(response.text)
            except ValidationError as exc:
                entry.outcome = "invalid"
                entry.error = _short_errors(exc)
                self.trace.add(entry)
                prompt = _reask_prompt(user, entry.error)
                continue
            self.trace.add(entry)
            return result
        raise InvalidOutput(f"{role}: invalid output after {MAX_REASKS} re-ask", last_text)

    async def _send(
        self, role: str, tier: Tier, limits: TierLimits, system: str, user: str, json_schema: dict
    ) -> tuple[ProviderResponse, int]:
        """Call the provider, retrying transient errors with exponential backoff and jitter.

        Rate limits and server errors get up to MAX_TRANSIENT_RETRIES retries. Timeouts get the
        tier's `max_timeout_retries`, because a slow model is usually slow again and each retry
        of a slow smart call spends scarce daily quota.
        """
        timeouts = 0
        for retry in range(MAX_TRANSIENT_RETRIES + 1):
            try:
                await self._limiter(tier).acquire()
            except QuotaExhausted as exc:
                self.trace.add(TraceEntry(role=role, model=limits.model, attempt=retry + 1, outcome="quota", error=str(exc)))
                raise
            started = time.perf_counter()
            try:
                async with self._semaphore:
                    response = await self.provider.generate(
                        limits.model, system, user, json_schema, limits.timeout_seconds
                    )
                return response, int((time.perf_counter() - started) * 1000)
            except TransientError as exc:
                latency_ms = int((time.perf_counter() - started) * 1000)
                self.trace.add(TraceEntry(role=role, model=limits.model, attempt=retry + 1, outcome="transient", latency_ms=latency_ms, error=str(exc)))
                if isinstance(exc, LLMTimeout):
                    timeouts += 1
                    if timeouts > limits.max_timeout_retries:
                        raise
                if retry == MAX_TRANSIENT_RETRIES:
                    raise
                if self.on_retry is not None:
                    await self.on_retry(role, retry_message(exc))
                await self._sleep(BACKOFF_BASE_SECONDS * 2**retry + random.uniform(0, 1))
            except PermanentError as exc:
                self.trace.add(TraceEntry(role=role, model=limits.model, attempt=retry + 1, outcome="permanent", error=str(exc)))
                raise
        raise AssertionError("unreachable")


def retry_message(exc: TransientError) -> str:
    """What the user sees while a transient error is retried."""
    if isinstance(exc, LLMTimeout):
        return "Gemini is slow to answer, retrying…"
    if "429" in str(exc):
        return "Gemini's rate limit was reached, retrying…"
    return "Gemini is busy right now, retrying…"


def _short_errors(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors()[:10]:
        location = ".".join(str(part) for part in err["loc"]) or "(root)"
        lines.append(f"- {location}: {err['msg']}")
    return "\n".join(lines)


def _reask_prompt(original: str, errors: str) -> str:
    return (
        f"{original}\n\n"
        "Your previous answer did not match the required JSON schema:\n"
        f"{errors}\n"
        "Return the complete corrected JSON only."
    )


# Providers


class GeminiProvider:
    def __init__(self, api_key: str):
        from google import genai

        self._client = genai.Client(api_key=api_key)

    async def generate(
        self, model: str, system: str, user: str, json_schema: dict, timeout: float
    ) -> ProviderResponse:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=json_schema,
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(model=model, contents=user, config=config),
                timeout=timeout,
            )
        except TimeoutError as exc:
            raise LLMTimeout(f"timed out after {timeout}s") from exc
        except errors.APIError as exc:
            if exc.code == 429 or exc.code >= 500:
                raise TransientError(f"HTTP {exc.code}: {exc.message}") from exc
            raise PermanentError(f"HTTP {exc.code}: {exc.message}") from exc

        usage = response.usage_metadata
        input_tokens = (usage.prompt_token_count or 0) if usage else 0
        output_tokens = ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else 0
        return ProviderResponse(
            text=response.text or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            finish_reason=_gemini_finish_reason(response),
        )


def _gemini_finish_reason(response) -> FinishReason:
    if not response.candidates:
        return "blocked"
    reason = response.candidates[0].finish_reason
    name = getattr(reason, "name", str(reason or ""))
    if name in ("STOP", ""):
        return "stop"
    if name == "MAX_TOKENS":
        return "max_tokens"
    if name in ("SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"):
        return "blocked"
    return "other"


Scripted = str | dict | BaseModel | ProviderResponse | Exception


class FakeLLM:
    """A scripted provider for tests and fault injection.

    Each call takes the next item from the script: a JSON string, dict or model is returned as
    a successful answer, a ProviderResponse is returned as is, and an Exception is raised.
    """

    def __init__(
        self,
        script: list[Scripted] | None = None,
        tokens: tuple[int, int] = (100, 50),
        delay: float = 0.0,
        responder: Callable[[str, str], Scripted] | None = None,
    ):
        """`script` answers calls in order; `responder(system, user)` answers by content instead,
        which keeps tests stable when agents run in parallel."""
        self.script = list(script or [])
        self.responder = responder
        self.calls: list[dict] = []
        self.tokens = tokens
        self.delay = delay
        self.active = 0
        self.max_active = 0

    async def generate(
        self, model: str, system: str, user: str, json_schema: dict, timeout: float
    ) -> ProviderResponse:
        self.calls.append({"model": model, "system": system, "user": user})
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.responder is not None:
                item = self.responder(system, user)
            elif self.script:
                item = self.script.pop(0)
            else:
                raise AssertionError("FakeLLM script ran out of responses")
            if isinstance(item, Exception):
                raise item
            if isinstance(item, ProviderResponse):
                return item
            if isinstance(item, BaseModel):
                text = item.model_dump_json()
            elif isinstance(item, dict):
                text = json.dumps(item)
            else:
                text = item
            return ProviderResponse(text=text, input_tokens=self.tokens[0], output_tokens=self.tokens[1], finish_reason="stop")
        finally:
            self.active -= 1


def make_provider(settings: Settings) -> Provider:
    if settings.provider == "gemini":
        if not settings.has_api_key:
            raise PermanentError("GEMINI_API_KEY is not set")
        return GeminiProvider(settings.api_key)
    raise PermanentError(f"Unknown LLM_PROVIDER {settings.provider!r}")
