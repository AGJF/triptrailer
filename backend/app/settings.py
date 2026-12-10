"""Runtime settings read from the environment (and the repo-root .env file if present)."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

Tier = Literal["smart", "fast"]

REPO_ROOT = Path(__file__).resolve().parents[2]


def _int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    return int(value) if value else default


def _price(name: str) -> float | None:
    value = os.getenv(name, "").strip()
    return float(value) if value else None


def _tier(name: str, default: Tier) -> Tier:
    value = os.getenv(name, "").strip().lower() or default
    if value not in ("smart", "fast"):
        raise ValueError(f"{name} must be 'smart' or 'fast', got {value!r}")
    return value  # type: ignore[return-value]


@dataclass(frozen=True)
class TierLimits:
    model: str
    rpm: int
    rpd: int
    price_input_per_m: float | None
    price_output_per_m: float | None
    timeout_seconds: int = 120
    max_timeout_retries: int = 3


@dataclass(frozen=True)
class Settings:
    provider: str
    api_key: str
    smart: TierLimits
    fast: TierLimits
    reader_tier: Tier
    reader_numbers_tier: Tier
    lawyer_tier: Tier
    max_concurrent_calls: int
    force_fault: str

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    def limits(self, tier: Tier) -> TierLimits:
        return self.smart if tier == "smart" else self.fast

    @classmethod
    def from_env(cls, env_file: Path | None = REPO_ROOT / ".env") -> "Settings":
        if env_file is not None:
            load_dotenv(env_file, override=False)
        return cls(
            provider=os.getenv("LLM_PROVIDER", "gemini").strip(),
            api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            smart=TierLimits(
                model=os.getenv("MODEL_SMART", "").strip(),
                rpm=_int("RPM_SMART", 5),
                rpd=_int("RPD_SMART", 20),
                price_input_per_m=_price("PRICE_SMART_INPUT_PER_M"),
                price_output_per_m=_price("PRICE_SMART_OUTPUT_PER_M"),
                timeout_seconds=_int("TIMEOUT_SMART", 300),
                max_timeout_retries=1,
            ),
            fast=TierLimits(
                model=os.getenv("MODEL_FAST", "").strip(),
                rpm=_int("RPM_FAST", 15),
                rpd=_int("RPD_FAST", 500),
                price_input_per_m=_price("PRICE_FAST_INPUT_PER_M"),
                price_output_per_m=_price("PRICE_FAST_OUTPUT_PER_M"),
                timeout_seconds=_int("TIMEOUT_FAST", 120),
                max_timeout_retries=3,
            ),
            reader_tier=_tier("MODEL_READER", "fast"),
            reader_numbers_tier=_tier("MODEL_READER_NUMBERS", "smart"),
            lawyer_tier=_tier("MODEL_LAWYERS", "fast"),
            max_concurrent_calls=_int("MAX_CONCURRENT_CALLS", 3),
            force_fault=os.getenv("FORCE_FAULT", "").strip(),
        )
