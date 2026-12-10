"""Check the API key and both model names with one tiny request each.

Usage (from backend/, venv active): python -m app.llm_check
Uses 1 smart and 1 fast request from the daily quota.
"""

import asyncio
import sys

from pydantic import BaseModel

from app.llm import LLMClient, LLMError, make_provider
from app.settings import Settings


class Hello(BaseModel):
    reply: str


async def main() -> int:
    settings = Settings.from_env()
    if not settings.has_api_key:
        print("GEMINI_API_KEY is not set in .env")
        return 1
    client = LLMClient(settings, make_provider(settings))
    ok = True
    for tier in ("smart", "fast"):
        model = settings.limits(tier).model
        try:
            result = await client.call_json("check", tier, "Reply in JSON.", "Say hello in three words.", Hello)
            entry = client.trace.entries[-1]
            print(f"OK   {tier:5} {model}: {result.reply!r} ({entry.input_tokens} in / {entry.output_tokens} out, {entry.latency_ms} ms)")
        except LLMError as exc:
            ok = False
            print(f"FAIL {tier:5} {model}: {type(exc).__name__}: {exc}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
