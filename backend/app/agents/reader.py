"""Reader agent: policy PDF text -> clause map for the chosen plan. Also detects the plan names.

CLI (from backend/, venv active):
    python -m app.agents.reader <pdf>                                  # list plans and table pages
    python -m app.agents.reader <pdf> --plan Plus                      # one-call Reader
    python -m app.agents.reader <pdf> --plan Plus --mode two_step      # texts, then a numbers pass
"""

import argparse
import asyncio
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Literal

from rapidfuzz import fuzz

from app.llm import LLMClient, LLMError, make_provider
from app.pdf import Page, PdfError, extract_pages, remove_running_lines
from app.prompt_loader import load_prompt, prompt_hash
from app.schemas import ClauseMap, ClauseNumbersList, PolicyPlans
from app.settings import REPO_ROOT, Settings, Tier
from app.text import normalise_for_match

CACHE_DIR = REPO_ROOT / "cache" / "clause_maps"
PLAN_DETECTOR_PAGES = 12
GROUNDING_MIN_RATIO = 90
GROUNDING_WINDOW_PAGES = 3
ReaderMode = Literal["one_call", "two_step"]


class NotTravelPolicy(Exception):
    user_message = "This doesn't look like a travel insurance policy. Please upload the policy wording PDF."


def format_pages(pages: list[Page]) -> str:
    return "\n".join(f"--- page {p.number} ---\n{p.text.strip()}" for p in pages)


def cache_key(pdf_bytes: bytes, plan: str, model: str) -> str:
    pdf = hashlib.sha256(pdf_bytes).hexdigest()[:16]
    plan_part = hashlib.sha256(plan.encode("utf-8")).hexdigest()[:8]
    model_part = model.replace("/", "_")
    return f"{pdf}_{plan_part}_{model_part}_{prompt_hash('reader')}"


def ungrounded_clause_ids(clause_map: ClauseMap, pages: list[Page]) -> list[str]:
    """Ids of clauses whose text does not appear in the policy (made up, reworded or looping).

    An exact match is searched in the whole policy. A fuzzy match is only searched near the
    clause's own page (its page and the next two), because fuzzy matching against a whole
    57-page policy is far too slow to run for hundreds of clauses.
    """
    page_text = {p.number: normalise_for_match(p.text) for p in pages}
    source = " ".join(page_text[p.number] for p in pages)
    bad = []
    for clause in clause_map.clauses:
        text = normalise_for_match(clause.text)
        if text in source:
            continue
        window = " ".join(page_text[n] for n in range(clause.page, clause.page + GROUNDING_WINDOW_PAGES) if n in page_text)
        if not window or len(text) > len(window) or fuzz.partial_ratio(text, window) < GROUNDING_MIN_RATIO:
            bad.append(clause.id)
    return bad


def _grounding_feedback(user: str, bad_ids: list[str]) -> str:
    return (
        f"{user}\n\n"
        f"In your previous answer, the text of these clauses was not copied word for word from the policy: "
        f"{', '.join(bad_ids)}. Return the complete clause map again, copying every clause's text exactly as printed."
    )


async def detect_plans(client: LLMClient, pages: list[Page]) -> PolicyPlans:
    user = "Policy text (first pages):\n\n" + format_pages(pages[:PLAN_DETECTOR_PAGES])
    plans = await client.call_json("plan_detector", "fast", load_prompt("plan_detector"), user, PolicyPlans)
    if not plans.is_travel_policy:
        raise NotTravelPolicy()
    return plans


async def _read_texts(
    client: LLMClient, pdf_bytes: bytes, pages: list[Page], plan: str, cache_dir: Path | None
) -> ClauseMap:
    """Step 1 (and the whole job in one-call mode): clause texts plus the model's own numbers, grounded."""
    tier = client.settings.reader_tier
    model = client.settings.limits(tier).model
    cache_file = cache_dir / f"{cache_key(pdf_bytes, plan, model)}.json" if cache_dir else None
    if cache_file and cache_file.exists():
        return ClauseMap.model_validate_json(cache_file.read_text(encoding="utf-8"))

    user = f"Chosen plan: {plan or 'the only plan in this policy'}\n\nPolicy text:\n\n{format_pages(pages)}"
    clause_map = await client.call_json("reader", tier, load_prompt("reader"), user, ClauseMap)
    if not clause_map.is_travel_policy:
        raise NotTravelPolicy()
    bad = ungrounded_clause_ids(clause_map, pages)
    if bad:
        retry = await client.call_json("reader", tier, load_prompt("reader"), _grounding_feedback(user, bad), ClauseMap)
        if retry.is_travel_policy and len(ungrounded_clause_ids(retry, pages)) < len(bad):
            clause_map = retry
        bad = ungrounded_clause_ids(clause_map, pages)
        clause_map = clause_map.model_copy(update={
            "clauses": [c for c in clause_map.clauses if c.id not in bad],
            "dropped_clause_ids": bad,
        })
    if cache_file:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(clause_map.model_dump_json(indent=2), encoding="utf-8")
    return clause_map


def numbers_prompt(plan: str, pages: list[Page], table_pages: list[int], clause_map: ClauseMap) -> str:
    wanted = set(table_pages) or {p.number for p in pages[:PLAN_DETECTOR_PAGES]}
    table_text = format_pages([p for p in pages if p.number in wanted])
    listed = [
        {"id": c.id, "section": c.section, "text_start": c.text[:300]}
        for c in clause_map.clauses
        if c.type in ("benefit", "limit")
    ]
    return (
        f"Chosen plan: {plan or 'the only plan in this policy'}\n\n"
        f"Benefit table pages:\n\n{table_text}\n\n"
        f"Clauses to fill in:\n{json.dumps(listed, ensure_ascii=False, indent=1)}"
    )


def apply_numbers(clause_map: ClauseMap, numbers: ClauseNumbersList) -> ClauseMap:
    """Replace each clause's numbers with the numbers pass's answer; ids it didn't return keep step 1's numbers."""
    by_id = {n.id: n for n in numbers.clauses}
    updated = [
        clause if clause.id not in by_id else clause.model_copy(update=by_id[clause.id].model_dump(exclude={"id"}))
        for clause in clause_map.clauses
    ]
    return clause_map.model_copy(update={"clauses": updated})


async def read_policy(
    client: LLMClient,
    pdf_bytes: bytes,
    plan: str,
    plan_assumed: bool = False,
    cache_dir: Path | None = CACHE_DIR,
    mode: ReaderMode = "one_call",
    numbers_tier: Tier = "smart",
    table_pages: list[int] | None = None,
) -> ClauseMap:
    """Return the clause map for `plan`.

    one_call: a single Reader call extracts texts and numbers.
    two_step: the Reader extracts texts, then a second call on the benefit-table pages fills in
    the numbers. Both steps are cached under prompt-versioned keys.
    """
    pages = remove_running_lines(extract_pages(pdf_bytes))
    clause_map = await _read_texts(client, pdf_bytes, pages, plan, cache_dir)

    if mode == "two_step":
        text_model = client.settings.limits(client.settings.reader_tier).model
        numbers_model = client.settings.limits(numbers_tier).model.replace("/", "_")
        key = f"{cache_key(pdf_bytes, plan, text_model)}_num_{numbers_model}_{prompt_hash('reader_numbers')}"
        cache_file = cache_dir / f"{key}.json" if cache_dir else None
        if cache_file and cache_file.exists():
            clause_map = ClauseMap.model_validate_json(cache_file.read_text(encoding="utf-8"))
        else:
            numbers = await client.call_json(
                "reader_numbers", numbers_tier, load_prompt("reader_numbers"),
                numbers_prompt(plan, pages, table_pages or [], clause_map), ClauseNumbersList,
            )
            clause_map = apply_numbers(clause_map, numbers)
            if cache_file:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(clause_map.model_dump_json(indent=2), encoding="utf-8")

    return clause_map.model_copy(update={"plan": plan or None, "plan_assumed": plan_assumed})


def print_clause_map(clause_map: ClauseMap) -> None:
    print(f"{clause_map.policy_name} | plan {clause_map.plan} | {len(clause_map.clauses)} clauses")
    for c in clause_map.clauses:
        amounts = {k: v for k, v in {
            "amount": c.amount_sgd, "per_h": c.per_hours, "max": c.max_sgd, "excess": c.excess_sgd,
        }.items() if v is not None}
        flag = " NOT COVERED ON PLAN" if c.not_covered_on_plan else ""
        print(f"  p{c.page:<3} {c.id:<24} {c.type:<10} {json.dumps(amounts)}{flag}  {c.text[:70]!r}")
    if clause_map.dropped_clause_ids:
        print(f"dropped (not found in policy): {clause_map.dropped_clause_ids}")


async def _cli(pdf_path: Path, plan: str | None, mode: ReaderMode, numbers_tier: Tier, no_cache: bool) -> int:
    settings = Settings.from_env()
    client = LLMClient(settings, make_provider(settings))
    pdf_bytes = pdf_path.read_bytes()
    started = time.perf_counter()
    try:
        plans = None
        if plan is None or mode == "two_step":
            plans = await detect_plans(client, extract_pages(pdf_bytes))
            print(f"Plans found: {plans.plans or '(single plan)'} | table pages: {plans.table_pages}")
        if plan is None:
            print("Run again with --plan <name> to build the clause map.")
            return 0
        clause_map = await read_policy(
            client, pdf_bytes, plan, cache_dir=None if no_cache else CACHE_DIR,
            mode=mode, numbers_tier=numbers_tier, table_pages=plans.table_pages if plans else None,
        )
    except (PdfError, NotTravelPolicy, LLMError) as exc:
        print(f"{type(exc).__name__}: {exc.user_message} ({exc})")
        return 1

    print_clause_map(clause_map)
    print(f"wall time: {time.perf_counter() - started:.0f}s")
    print("trace:", json.dumps(client.trace.by_role()) if client.trace.entries else "loaded from cache, no LLM call")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--plan")
    parser.add_argument("--mode", choices=["one_call", "two_step"], default="one_call")
    parser.add_argument("--numbers-tier", choices=["smart", "fast"], default="smart")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()
    sys.exit(asyncio.run(_cli(args.pdf, args.plan, args.mode, args.numbers_tier, args.no_cache)))
