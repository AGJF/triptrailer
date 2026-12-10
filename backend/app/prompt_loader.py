"""Loads agent prompts from backend/app/prompts/*.md."""

import hashlib
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def prompt_hash(name: str) -> str:
    """Short hash of a prompt file; any edit to the prompt changes it."""
    return hashlib.sha256(load_prompt(name).encode("utf-8")).hexdigest()[:12]
