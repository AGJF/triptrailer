import asyncio
import random
import time
from pathlib import Path

import pytest

from app.agents import reader
from app.agents.reader import (
    NotTravelPolicy,
    chunk_pages,
    detect_plans,
    format_pages,
    merge_chunks,
    read_policy,
    table_pages_for_numbers,
    text_cache_key,
    ungrounded_clause_ids,
)
from app.llm import FakeLLM, LLMClient, TransientError
from app.pdf import Page
from app.schemas import ClauseText, ClauseTextMap
from tests.test_llm import make_settings

DEMOSURE = Path(__file__).resolve().parents[2] / "data" / "demo_policy" / "demosure.pdf"

T_2_1 = {"id": "2.1", "section": "Medical", "page": 1, "type": "benefit",
         "text": "We will pay the medical expenses charged by a licensed hospital or doctor overseas"}
T_2_2 = {"id": "2.2", "section": "Medical", "page": 1, "type": "limit",
         "text": "You must pay the first $100 of each claim under this section (the excess)."}
T_4_1 = {"id": "4.1", "section": "Baggage", "page": 1, "type": "benefit",
         "text": "We will pay for loss of, theft of or damage to your baggage and personal belongings during the trip, "
                 "up to $3,000 in total and up to $500 for any one item, pair or set."}
LOOPING = {"id": "1.1", "section": "Definitions", "page": 1, "type": "definition",
           "text": '"You" means the insured person named in the policy schedule' + " schedule" * 200}
TEXT_MAP = {"policy_name": "DemoSure", "clauses": [T_2_1, T_2_2, T_4_1]}
NUMBERS = {"clauses": [
    {"id": "2.1", "max_sgd": 200000, "excess_sgd": 100},
    {"id": "2.2", "excess_sgd": 100},
    {"id": "4.1", "amount_sgd": 500, "max_sgd": 3000},
]}


def make_client(script):
    fake = FakeLLM(script)
    return LLMClient(make_settings(), fake), fake


def read(client, tmp_path, plan="", **kwargs):
    return asyncio.run(read_policy(client, DEMOSURE.read_bytes(), plan, cache_dir=tmp_path, **kwargs))


def pages_of(n: int, headings: dict[int, str] | None = None) -> list[Page]:
    headings = headings or {}
    return [Page(i, f"{headings.get(i, 'continued text')}\nbody of page {i}") for i in range(1, n + 1)]


# Chunking


def test_format_pages_adds_markers():
    assert format_pages([Page(1, "one\n"), Page(2, "two")]) == "--- page 1 ---\none\n--- page 2 ---\ntwo"


def test_short_policy_is_one_chunk():
    assert len(chunk_pages(pages_of(15))) == 1


def test_chunks_cut_at_section_heading_and_overlap_one_page():
    pages = pages_of(40, {12: "SECTION 16 • TRAVEL DELAY", 25: "Section 20 Valuables"})
    chunks = chunk_pages(pages)
    assert chunks[0][-1].number == 11
    assert chunks[1][0].number == 11
    assert chunks[1][-1].number == 24
    assert chunks[2][0].number == 24
    assert chunks[-1][-1].number == 40


def test_chunks_fall_back_to_fixed_cut_without_headings():
    chunks = chunk_pages(pages_of(40))
    assert chunks[0][-1].number == 10
    assert chunks[1][0].number == 10


def test_merge_drops_overlap_duplicates_and_cut_off_clauses():
    full = ClauseText(id="5.3", section="Passport", page=10, type="benefit", text="we will pay the fees to replace it up to $500")
    cut = ClauseText(id="5.3", section="Passport", page=10, type="benefit", text="we will pay the fees")
    other = ClauseText(id="6.1", section="Baggage", page=11, type="benefit", text="we pay for bags")
    merged = merge_chunks([ClauseTextMap(clauses=[cut]), ClauseTextMap(clauses=[full, other])])
    assert [c.text for c in merged] == [full.text, other.text]


def test_merge_keeps_same_text_in_different_sections_and_makes_ids_unique():
    a = ClauseText(id="excl-1", section="Section 4", page=3, type="exclusion", text="Anything in the General Exceptions.")
    b = ClauseText(id="excl-1", section="Section 19", page=30, type="exclusion", text="Anything in the General Exceptions.")
    merged = merge_chunks([ClauseTextMap(clauses=[a]), ClauseTextMap(clauses=[b])])
    assert [c.id for c in merged] == ["excl-1", "excl-1-2"]


# Grounding


def test_grounding_is_fast_on_a_long_policy():
    rng = random.Random(0)
    words = ["cover", "claim", "travel", "baggage", "medical", "delay", "policy", "insured", "trip", "excess"]
    pages = [Page(n, " ".join(rng.choice(words) for _ in range(500))) for n in range(1, 61)]
    clauses = []
    for i in range(300):
        page = pages[i % 60]
        start = rng.randrange(0, len(page.text) - 400)
        clauses.append(ClauseText(id=f"c{i}", section="s", page=page.number, type="benefit",
                                  text=page.text[start:start + 300] + " slightly reworded"))
    started = time.perf_counter()
    assert ungrounded_clause_ids(clauses, pages) == []
    assert time.perf_counter() - started < 5


def test_grounding_rejects_text_from_the_wrong_part_of_the_policy():
    pages = [Page(1, "alpha beta gamma"), Page(2, "delta"), Page(3, "epsilon"), Page(4, "zeta"),
             Page(5, "the real clause text about lost passports and fees")]
    clause = ClauseText(id="x", section="s", page=1, type="benefit", text="the real clause text about lost passport and fee")
    assert ungrounded_clause_ids([clause], pages) == ["x"]


# Full read on DemoSure


def test_text_pass_then_numbers_pass(tmp_path):
    client, fake = make_client([TEXT_MAP, NUMBERS])
    clause_map = read(client, tmp_path, plan="Plus", plan_assumed=True)
    text_call, numbers_call = fake.calls
    assert text_call["model"] == "fast-model"
    assert "Chosen plan" not in text_call["user"]
    assert "DemoSure (fictional)" not in text_call["user"]
    assert numbers_call["model"] == "smart-model"
    assert numbers_call["user"].startswith("Chosen plan: Plus")
    assert "$500 for any one item" in numbers_call["user"]
    assert clause_map.get("2.1").excess_sgd == 100
    assert (clause_map.get("4.1").amount_sgd, clause_map.get("4.1").max_sgd) == (500, 3000)
    assert (clause_map.plan, clause_map.plan_assumed) == ("Plus", True)


def test_second_read_uses_cache(tmp_path):
    client, fake = make_client([TEXT_MAP, NUMBERS])
    first = read(client, tmp_path, plan="Plus")
    second = read(client, tmp_path, plan="Plus")
    assert len(fake.calls) == 2
    assert first.clauses == second.clauses


def test_text_pass_is_shared_between_plans(tmp_path):
    client, fake = make_client([TEXT_MAP, NUMBERS, NUMBERS])
    read(client, tmp_path, plan="Plus")
    read(client, tmp_path, plan="Lite")
    assert [c["model"] for c in fake.calls] == ["fast-model", "smart-model", "smart-model"]


def test_prompt_edit_changes_text_cache_key(monkeypatch):
    pdf = DEMOSURE.read_bytes()
    base = text_cache_key(pdf, "fast-model")
    monkeypatch.setattr(reader, "prompt_hash", lambda name: "edited")
    assert text_cache_key(pdf, "fast-model") != base


def test_looping_clause_gets_targeted_fix(tmp_path):
    fixed = {"clauses": [{"id": "1.1", "text": '"You" means the insured person named in the policy schedule.'}]}
    client, fake = make_client([dict(TEXT_MAP, clauses=[*TEXT_MAP["clauses"], LOOPING]), fixed, NUMBERS])
    clause_map = read(client, tmp_path)
    fix_call = fake.calls[1]
    assert '"id": "1.1"' in fix_call["user"]
    assert '"id": "2.1"' not in fix_call["user"]
    assert clause_map.get("1.1").text.startswith('"You" means')
    assert clause_map.dropped_clause_ids == []


def test_unfixable_clause_is_dropped_and_never_cached(tmp_path):
    still_bad = {"clauses": [{"id": "1.1", "text": LOOPING["text"]}]}
    client, _ = make_client([dict(TEXT_MAP, clauses=[*TEXT_MAP["clauses"], LOOPING]), still_bad, NUMBERS])
    clause_map = read(client, tmp_path)
    assert clause_map.get("1.1") is None
    assert clause_map.dropped_clause_ids == ["1.1"]
    assert all("schedule schedule" not in f.read_text(encoding="utf-8") for f in tmp_path.iterdir())


def test_failed_fix_call_does_not_crash_the_reader(tmp_path):
    client, _ = make_client([dict(TEXT_MAP, clauses=[*TEXT_MAP["clauses"], LOOPING]), *[TransientError("503")] * 4, NUMBERS])
    client._sleep = _no_sleep
    clause_map = read(client, tmp_path)
    assert clause_map.get("2.1") is not None
    assert clause_map.dropped_clause_ids == ["1.1"]


async def _no_sleep(seconds: float) -> None:
    return None


# Numbers pages and plan detection


def test_numbers_pass_gets_summary_pages_and_inline_plan_tables():
    pages = [Page(1, "Summary table"), Page(2, "We will pay the following amount:\nLite Plus Prestige\nS$200"),
             Page(3, "Plus only mentioned once"), Page(4, "General text")]
    chosen = table_pages_for_numbers(pages, ["Lite", "Plus", "Prestige"], [1])
    assert [p.number for p in chosen] == [1, 2]


def test_plan_detector_uses_fast_model_and_first_pages():
    client, fake = make_client([{"is_travel_policy": True, "plans": ["Lite", "Plus", "Prestige"], "table_pages": [4, 5]}])
    plans = asyncio.run(detect_plans(client, [Page(n, f"text {n}") for n in range(1, 30)]))
    assert plans.table_pages == [4, 5]
    assert fake.calls[0]["model"] == "fast-model"
    assert "--- page 12 ---" in fake.calls[0]["user"]
    assert "--- page 13 ---" not in fake.calls[0]["user"]


def test_plan_detector_rejects_non_travel_document():
    client, _ = make_client([{"is_travel_policy": False, "plans": []}])
    with pytest.raises(NotTravelPolicy):
        asyncio.run(detect_plans(client, [Page(1, "a home insurance brochure")]))


def test_conflict_note_reaches_the_clause_map(tmp_path):
    note = "Summary table: S$600 per article (Plus). Clause text: S$700 for any article."
    numbers = {"clauses": [{"id": "4.1", "max_sgd": 3000, "conflict_note": note}]}
    client, _ = make_client([TEXT_MAP, numbers])
    clause = read(client, tmp_path, plan="Plus").get("4.1")
    assert (clause.amount_sgd, clause.max_sgd, clause.conflict_note) == (None, 3000, note)


def test_index_entries_are_not_kept_as_definitions(tmp_path):
    from app.agents.reader import is_empty_definition

    index_entry = ClauseText(id="def-extreme-sport", section="Words with special meaning", page=3,
                             type="definition", text="Extreme sport")
    repeats_term = ClauseText(id="def-trip", section="Trip", page=3, type="definition", text="Trip.")
    real = ClauseText(id="def-extreme-sport-2", section="Extreme sport", page=45, type="definition",
                      text="Refers to activities that involve a high level of inherent risk.")
    short_exclusion = ClauseText(id="x", section="Exclusions", page=9, type="exclusion", text="War.")
    assert is_empty_definition(index_entry)
    assert is_empty_definition(repeats_term)
    assert not is_empty_definition(real)
    assert not is_empty_definition(short_exclusion)


def test_reader_drops_index_definitions(tmp_path):
    index_entry = {"id": "def-extreme-sport", "section": "Words with special meaning", "page": 1,
                   "type": "definition", "text": "Extreme sport"}
    client, _ = make_client([dict(TEXT_MAP, clauses=[index_entry, *TEXT_MAP["clauses"]]), NUMBERS])
    clause_map = read(client, tmp_path)
    assert clause_map.get("def-extreme-sport") is None
    assert clause_map.get("2.1") is not None


def test_numbers_from_the_backup_model_are_labelled_and_not_cached(tmp_path):
    client, fake = make_client([TEXT_MAP, *[TransientError("503")] * 4, NUMBERS])
    client._sleep = _no_sleep
    clause_map = read(client, tmp_path, plan="Plus")
    assert clause_map.numbers_fallback is True
    assert [c["model"] for c in fake.calls][-1] == "fast-model"
    assert not any("_num_" in f.name for f in tmp_path.iterdir())
