"""Reader agent: policy PDF -> clause map for the chosen plan, in two passes.

1. Text pass (fast model): the policy is split into ~10-page chunks at section headings, with one
   page of overlap, and the chunks are read in parallel. Results are merged, de-duplicated and
   grounded (every clause's text must appear in the policy); failing clauses get one targeted
   re-ask, and anything still not found is dropped. This pass does not depend on the plan.
2. Numbers pass (smart model): the summary-table pages plus any page with a plan table inside a
   clause are read once to fill in the chosen plan's amounts, caps, excesses and "Not Covered" flags.

Both passes are cached under prompt-versioned keys.

CLI (from backend/, venv active):
    python -m app.agents.reader <pdf>               # list plans and table pages
    python -m app.agents.reader <pdf> --plan Plus   # build (or load) the clause map
"""

import argparse
import asyncio
import hashlib
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from rapidfuzz import fuzz

from app.llm import LLMClient, LLMError, make_provider
from app.pdf import Page, PdfError, extract_pages, remove_running_lines
from app.prompt_loader import load_prompt, prompt_hash
from app.schemas import (
    Clause,
    ClauseMap,
    ClauseNumbersList,
    ClauseText,
    ClauseTextFixes,
    ClauseTextMap,
    PolicyPlans,
)
from app.settings import REPO_ROOT, Settings
from app.text import normalise_for_match

CACHE_DIR = REPO_ROOT / "cache" / "clause_maps"
TEXT_PASS_VERSION = "2"  # bump when chunking, merging or filtering code changes
PLAN_DETECTOR_PAGES = 12
CHUNK_TARGET_PAGES = 10
CHUNK_SLACK_PAGES = 5
GROUNDING_MIN_RATIO = 90
GROUNDING_WINDOW_PAGES = 3

SECTION_HEADING = re.compile(
    r"^\s*(section\s+\d+|general\s+(exceptions|exclusions|conditions)|definitions\b|"
    r"important\s+information|optional\s+cover|free\s+extensions|what\s+you.re\s+covered\s+for|"
    r"protecting\s+you|making\s+a\s+claim)",
    re.IGNORECASE,
)


class NotTravelPolicy(Exception):
    user_message = "This doesn't look like a travel insurance policy. Please upload the policy wording PDF."


def format_pages(pages: list[Page]) -> str:
    return "\n".join(f"--- page {p.number} ---\n{p.text.strip()}" for p in pages)


def _pdf_hash(pdf_bytes: bytes) -> str:
    return hashlib.sha256(pdf_bytes).hexdigest()[:16]


def text_cache_key(pdf_bytes: bytes, model: str) -> str:
    return f"{_pdf_hash(pdf_bytes)}_text_{model.replace('/', '_')}_{prompt_hash('reader')}_v{TEXT_PASS_VERSION}"


def numbers_cache_key(pdf_bytes: bytes, text_model: str, plan: str, numbers_model: str) -> str:
    plan_part = hashlib.sha256(plan.encode("utf-8")).hexdigest()[:8]
    return (
        f"{text_cache_key(pdf_bytes, text_model)}_num_{plan_part}_"
        f"{numbers_model.replace('/', '_')}_{prompt_hash('reader_numbers')}"
    )


# Chunking


def starts_section(page: Page) -> bool:
    lines = [l for l in page.text.splitlines() if l.strip()][:4]
    return any(SECTION_HEADING.match(l) for l in lines)


def chunk_pages(pages: list[Page], target: int = CHUNK_TARGET_PAGES, slack: int = CHUNK_SLACK_PAGES) -> list[list[Page]]:
    """Split pages into chunks of about `target` pages, cutting where a new section starts.

    Each chunk after the first repeats the previous chunk's last page, so a clause that crosses the
    cut appears whole in at least one chunk. Duplicates are removed when the chunks are merged.
    """
    if len(pages) <= target + slack:
        return [pages]
    chunks = []
    start = 0
    while start < len(pages):
        end = start + target
        if end + slack >= len(pages):
            chunks.append(pages[start:])
            break
        cut = next((i for i in range(end, end + slack) if starts_section(pages[i])), end)
        chunks.append(pages[start:cut])
        start = cut - 1
    return chunks


def merge_chunks(results: list[ClauseTextMap]) -> list[ClauseText]:
    """Merge chunk results: drop a clause whose text is contained in a longer clause of the same
    section (the overlap page, or a clause cut off at a chunk's end), then make ids unique."""
    clauses = [c for result in results for c in result.clauses]
    norms = [normalise_for_match(c.text) for c in clauses]
    sections = [normalise_for_match(c.section) for c in clauses]
    kept: list[int] = []
    for i in sorted(range(len(clauses)), key=lambda i: -len(norms[i])):
        if any(sections[i] == sections[k] and norms[i] in norms[k] for k in kept):
            continue
        kept.append(i)

    merged = []
    seen: Counter[str] = Counter()
    for i in sorted(kept):
        clause = clauses[i]
        seen[clause.id] += 1
        if seen[clause.id] > 1:
            clause = clause.model_copy(update={"id": f"{clause.id}-{seen[clause.id]}"})
        merged.append(clause)
    return merged


def is_empty_definition(clause: ClauseText) -> bool:
    """A "definition" with no meaning in it, such as a word copied from an index of defined terms."""
    if clause.type != "definition":
        return False
    text = normalise_for_match(clause.text).strip(" .:\"'")
    term = normalise_for_match(clause.section).strip(" .:\"'")
    return len(text.split()) <= 3 or text == term


# Grounding


def ungrounded_clause_ids(clauses: list[ClauseText] | list[Clause], pages: list[Page]) -> list[str]:
    """Ids of clauses whose text does not appear in the policy (made up, reworded or looping).

    An exact match is searched in the whole policy. A fuzzy match is only searched near the
    clause's own page (its page and the next two), because fuzzy matching against a whole
    57-page policy is far too slow to run for hundreds of clauses.
    """
    page_text = {p.number: normalise_for_match(p.text) for p in pages}
    source = " ".join(page_text[p.number] for p in pages)
    bad = []
    for clause in clauses:
        text = normalise_for_match(clause.text)
        if text in source:
            continue
        window = " ".join(page_text[n] for n in range(clause.page, clause.page + GROUNDING_WINDOW_PAGES) if n in page_text)
        if not window or len(text) > len(window) or fuzz.partial_ratio(text, window) < GROUNDING_MIN_RATIO:
            bad.append(clause.id)
    return bad


def _fix_prompt(bad: list[ClauseText], pages: list[Page]) -> str:
    wanted = {n for c in bad for n in range(c.page, c.page + GROUNDING_WINDOW_PAGES)}
    listed = [{"id": c.id, "section": c.section, "page": c.page, "your_text": c.text} for c in bad]
    return (
        "In your earlier answer, the text of these clauses was not copied word for word from the policy. "
        "For each one, find the clause in the pages below and return its exact text. Copy only the clause's "
        "sentences; leave out table cells. Return only these ids.\n\n"
        f"Clauses to fix:\n{json.dumps(listed, ensure_ascii=False, indent=1)}\n\n"
        f"Pages:\n\n{format_pages([p for p in pages if p.number in wanted])}"
    )


# Passes


async def detect_plans(client: LLMClient, pages: list[Page]) -> PolicyPlans:
    user = "Policy text (first pages):\n\n" + format_pages(pages[:PLAN_DETECTOR_PAGES])
    plans = await client.call_json("plan_detector", "fast", load_prompt("plan_detector"), user, PolicyPlans)
    if not plans.is_travel_policy:
        raise NotTravelPolicy()
    return plans


async def read_texts(client: LLMClient, pages: list[Page]) -> tuple[str | None, list[ClauseText], list[str]]:
    """Text pass: parallel chunks, merge, ground, one targeted re-ask, drop what is still not found."""
    tier = client.settings.reader_tier
    chunks = chunk_pages(pages)
    system = load_prompt("reader")

    async def read_chunk(index: int, chunk: list[Page]) -> ClauseTextMap:
        part = f"Part {index + 1} of {len(chunks)}, pages {chunk[0].number} to {chunk[-1].number}.\n\n" if len(chunks) > 1 else ""
        return await client.call_json("reader", tier, system, f"{part}Policy text:\n\n{format_pages(chunk)}", ClauseTextMap)

    results = await asyncio.gather(*(read_chunk(i, c) for i, c in enumerate(chunks)))
    policy_name = next((r.policy_name for r in results if r.policy_name), None)
    clauses = [c for c in merge_chunks(list(results)) if not is_empty_definition(c)]

    bad_ids = ungrounded_clause_ids(clauses, pages)
    if bad_ids:
        bad = [c for c in clauses if c.id in bad_ids]
        try:
            fixes = await client.call_json("reader_fix", tier, system, _fix_prompt(bad, pages), ClauseTextFixes)
            fixed_text = {f.id: f.text for f in fixes.clauses}
            clauses = [c.model_copy(update={"text": fixed_text[c.id]}) if c.id in fixed_text else c for c in clauses]
        except LLMError:
            pass
        bad_ids = ungrounded_clause_ids(clauses, pages)
        clauses = [c for c in clauses if c.id not in bad_ids]
    return policy_name, clauses, bad_ids


def table_pages_for_numbers(pages: list[Page], plans: list[str], table_pages: list[int]) -> list[Page]:
    """Summary-table pages plus any page that names at least two plans (a plan table inside a clause)."""
    wanted = set(table_pages)
    if len(plans) >= 2:
        for page in pages:
            if sum(bool(re.search(rf"\b{re.escape(name)}\b", page.text)) for name in plans) >= 2:
                wanted.add(page.number)
    return [p for p in pages if p.number in wanted]


def numbers_prompt(plan: str, number_pages: list[Page], clauses: list[Clause]) -> str:
    listed = [{"id": c.id, "section": c.section, "text": c.text} for c in clauses if c.type in ("benefit", "limit")]
    pages_text = format_pages(number_pages) if number_pages else "(no separate table pages; the numbers are in the clause texts)"
    return (
        f"Chosen plan: {plan or 'the only plan in this policy'}\n\n"
        f"Table pages:\n\n{pages_text}\n\n"
        f"Clauses to fill in:\n{json.dumps(listed, ensure_ascii=False, indent=1)}"
    )


def apply_numbers(clause_map: ClauseMap, numbers: ClauseNumbersList) -> ClauseMap:
    """Copy the numbers pass's answer onto matching clause ids; unknown ids are ignored."""
    by_id = {n.id: n for n in numbers.clauses}
    updated = [
        c if c.id not in by_id else c.model_copy(update=by_id[c.id].model_dump(exclude={"id"}))
        for c in clause_map.clauses
    ]
    return clause_map.model_copy(update={"clauses": updated})


def _load(path: Path | None) -> ClauseMap | None:
    if path and path.exists():
        return ClauseMap.model_validate_json(path.read_text(encoding="utf-8"))
    return None


def _save(path: Path | None, clause_map: ClauseMap) -> None:
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(clause_map.model_dump_json(indent=2), encoding="utf-8")


async def read_policy(
    client: LLMClient,
    pdf_bytes: bytes,
    plan: str,
    plans: list[str] | None = None,
    table_pages: list[int] | None = None,
    plan_assumed: bool = False,
    cache_dir: Path | None = CACHE_DIR,
    cached: list[str] | None = None,
) -> ClauseMap:
    """Return the clause map for `plan`, reusing cached passes where possible.

    The roles served from the cache ("reader", "reader_numbers") are added to `cached`, so the
    run can say why they made no call.
    """
    cached = cached if cached is not None else []
    settings = client.settings
    text_model = settings.limits(settings.reader_tier).model
    numbers_model = settings.limits(settings.reader_numbers_tier).model
    text_file = cache_dir / f"{text_cache_key(pdf_bytes, text_model)}.json" if cache_dir else None
    numbers_file = cache_dir / f"{numbers_cache_key(pdf_bytes, text_model, plan, numbers_model)}.json" if cache_dir else None

    clause_map = _load(numbers_file)
    if clause_map is not None:
        cached.extend(["reader", "reader_numbers"])
    else:
        pages = remove_running_lines(extract_pages(pdf_bytes))
        text_map = _load(text_file)
        if text_map is not None:
            cached.append("reader")
        else:
            policy_name, texts, dropped = await read_texts(client, pages)
            text_map = ClauseMap(
                is_travel_policy=True,
                policy_name=policy_name,
                clauses=[Clause(**t.model_dump()) for t in texts],
                dropped_clause_ids=dropped,
            )
            _save(text_file, text_map)
        number_pages = table_pages_for_numbers(pages, plans or [], table_pages or [])
        numbers = await client.call_json(
            "reader_numbers", settings.reader_numbers_tier, load_prompt("reader_numbers"),
            numbers_prompt(plan, number_pages, text_map.clauses), ClauseNumbersList,
        )
        clause_map = apply_numbers(text_map, numbers)
        if "reader_numbers" in client.fallbacks:
            clause_map = clause_map.model_copy(update={"numbers_fallback": True})
        else:
            _save(numbers_file, clause_map)

    return clause_map.model_copy(update={"plan": plan or None, "plan_assumed": plan_assumed})


# CLI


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


async def _cli(pdf_path: Path, plan: str | None, no_cache: bool) -> int:
    settings = Settings.from_env()
    client = LLMClient(settings, make_provider(settings))
    pdf_bytes = pdf_path.read_bytes()
    started = time.perf_counter()
    try:
        detected = await detect_plans(client, extract_pages(pdf_bytes))
        print(f"Plans found: {detected.plans or '(single plan)'} | table pages: {detected.table_pages}")
        if plan is None:
            print("Run again with --plan <name> to build the clause map (use --plan '' for a single-plan policy).")
            return 0
        clause_map = await read_policy(
            client, pdf_bytes, plan, plans=detected.plans, table_pages=detected.table_pages,
            cache_dir=None if no_cache else CACHE_DIR,
        )
    except (PdfError, NotTravelPolicy, LLMError) as exc:
        print(f"{type(exc).__name__}: {exc.user_message} ({exc})")
        return 1

    print_clause_map(clause_map)
    print(f"wall time: {time.perf_counter() - started:.0f}s")
    print("trace:", json.dumps(client.trace.by_role()))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--plan")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()
    sys.exit(asyncio.run(_cli(args.pdf, args.plan, args.no_cache)))
