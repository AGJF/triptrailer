import asyncio
from pathlib import Path

import pytest

from app.agents import reader
from app.agents.reader import NotTravelPolicy, cache_key, detect_plans, format_pages, read_policy
from app.llm import FakeLLM, LLMClient
from app.pdf import Page
from tests.test_llm import make_settings

DEMOSURE = Path(__file__).resolve().parents[2] / "data" / "demo_policy" / "demosure.pdf"

CLAUSE_MAP = {
    "is_travel_policy": True,
    "policy_name": "DemoSure",
    "clauses": [
        {"id": "2.1", "section": "Medical", "page": 1, "type": "benefit",
         "text": "We will pay the medical expenses charged by a licensed hospital or doctor overseas",
         "amount_sgd": 200000, "excess_sgd": 100},
    ],
}
SPLIT_4_1 = {"id": "4.1", "section": "Baggage", "page": 1, "type": "benefit",
             "text": "We will pay for loss of, theft of or damage to your baggage and personal belongings during the trip, "
                     "up to $3,000 in total and up to $500 for any one item, pair or set.",
             "amount_sgd": 500, "max_sgd": 3000}
LOOPING = {"id": "1.1", "section": "Definitions", "page": 1, "type": "definition",
           "text": '"You" means the insured person named in the policy schedule' + " schedule" * 200}


def make_client(script):
    fake = FakeLLM(script)
    return LLMClient(make_settings(), fake), fake


def test_format_pages_adds_markers():
    text = format_pages([Page(1, "one\n"), Page(2, "two")])
    assert text == "--- page 1 ---\none\n--- page 2 ---\ntwo"


def test_reader_sends_plan_and_page_markers_and_sets_plan_in_code(tmp_path):
    client, fake = make_client([CLAUSE_MAP])
    clause_map = asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "Plus", plan_assumed=True, cache_dir=tmp_path))
    user = fake.calls[0]["user"]
    assert user.startswith("Chosen plan: Plus")
    assert "--- page 2 ---" in user
    assert fake.calls[0]["model"] == "smart-model"
    assert (clause_map.plan, clause_map.plan_assumed) == ("Plus", True)


def test_reader_uses_cache_on_second_read(tmp_path):
    client, fake = make_client([CLAUSE_MAP])
    pdf = DEMOSURE.read_bytes()
    first = asyncio.run(read_policy(client, pdf, "Plus", cache_dir=tmp_path))
    second = asyncio.run(read_policy(client, pdf, "Plus", cache_dir=tmp_path))
    assert len(fake.calls) == 1
    assert first.clauses == second.clauses


def test_cache_key_changes_with_plan_model_and_prompt(monkeypatch):
    pdf = DEMOSURE.read_bytes()
    base = cache_key(pdf, "Plus", "model-a")
    assert cache_key(pdf, "Lite", "model-a") != base
    assert cache_key(pdf, "Plus", "model-b") != base
    monkeypatch.setattr(reader, "prompt_hash", lambda name: "edited")
    assert cache_key(pdf, "Plus", "model-a") != base


def test_reader_rejects_non_travel_document(tmp_path):
    client, _ = make_client([{"is_travel_policy": False, "policy_name": None, "clauses": []}])
    with pytest.raises(NotTravelPolicy):
        asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "", cache_dir=tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_reader_reasks_on_duplicate_ids(tmp_path):
    duplicate = dict(CLAUSE_MAP, clauses=CLAUSE_MAP["clauses"] * 2)
    client, fake = make_client([duplicate, CLAUSE_MAP])
    clause_map = asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "Plus", cache_dir=tmp_path))
    assert len(clause_map.clauses) == 1
    assert "unique" in fake.calls[1]["user"]


def test_plan_detector_uses_fast_model_and_first_pages():
    client, fake = make_client([{"is_travel_policy": True, "plans": ["Lite", "Plus", "Prestige"]}])
    pages = [Page(n, f"text {n}") for n in range(1, 30)]
    plans = asyncio.run(detect_plans(client, pages))
    assert plans.plans == ["Lite", "Plus", "Prestige"]
    assert fake.calls[0]["model"] == "fast-model"
    assert "--- page 12 ---" in fake.calls[0]["user"]
    assert "--- page 13 ---" not in fake.calls[0]["user"]


def test_plan_detector_rejects_non_travel_document():
    client, _ = make_client([{"is_travel_policy": False, "plans": []}])
    with pytest.raises(NotTravelPolicy):
        asyncio.run(detect_plans(client, [Page(1, "a home insurance brochure")]))


def test_clause_split_across_pages_is_grounded(tmp_path):
    client, fake = make_client([dict(CLAUSE_MAP, clauses=[SPLIT_4_1])])
    clause_map = asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "", cache_dir=tmp_path))
    assert clause_map.get("4.1") is not None
    assert "$500 for any one item" in clause_map.get("4.1").text
    assert clause_map.dropped_clause_ids == []
    assert "DemoSure (fictional)" not in fake.calls[0]["user"]


def test_looping_clause_is_reasked_then_dropped_and_not_cached_as_garbage(tmp_path):
    looping = dict(CLAUSE_MAP, clauses=CLAUSE_MAP["clauses"] + [LOOPING])
    client, fake = make_client([looping, looping])
    clause_map = asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "", cache_dir=tmp_path))
    assert len(fake.calls) == 2
    assert "1.1" in fake.calls[1]["user"]
    assert [c.id for c in clause_map.clauses] == ["2.1"]
    assert clause_map.dropped_clause_ids == ["1.1"]
    cached = next(tmp_path.iterdir()).read_text(encoding="utf-8")
    assert "schedule schedule" not in cached


def test_grounding_retry_is_used_when_it_fixes_the_clause(tmp_path):
    reworded = dict(CLAUSE_MAP, clauses=[dict(SPLIT_4_1, text="We pay up to $500 per item for lost bags.")])
    client, _ = make_client([reworded, dict(CLAUSE_MAP, clauses=[SPLIT_4_1])])
    clause_map = asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "", cache_dir=tmp_path))
    assert clause_map.get("4.1").text.startswith("We will pay for loss of")
    assert clause_map.dropped_clause_ids == []


def test_two_step_numbers_pass_overrides_numbers_and_uses_table_pages(tmp_path):
    step1 = dict(CLAUSE_MAP, clauses=[SPLIT_4_1])
    numbers = {"clauses": [{"id": "4.1", "amount_sgd": 600, "max_sgd": 5000, "not_covered_on_plan": False},
                           {"id": "9.9", "amount_sgd": 1}]}
    client, fake = make_client([step1, numbers])
    clause_map = asyncio.run(read_policy(
        client, DEMOSURE.read_bytes(), "Plus", cache_dir=tmp_path,
        mode="two_step", numbers_tier="smart", table_pages=[2],
    ))
    clause = clause_map.get("4.1")
    assert (clause.amount_sgd, clause.max_sgd) == (600, 5000)
    assert clause.text == SPLIT_4_1["text"]
    assert clause_map.get("9.9") is None
    numbers_call = fake.calls[1]
    assert numbers_call["model"] == "smart-model"
    assert "--- page 2 ---" in numbers_call["user"] and "--- page 1 ---" not in numbers_call["user"]
    assert '"id": "4.1"' in numbers_call["user"]


def test_two_step_reuses_both_caches(tmp_path):
    step1 = dict(CLAUSE_MAP, clauses=[SPLIT_4_1])
    numbers = {"clauses": [{"id": "4.1", "amount_sgd": 600}]}
    client, fake = make_client([step1, numbers])
    for _ in range(2):
        asyncio.run(read_policy(client, DEMOSURE.read_bytes(), "Plus", cache_dir=tmp_path, mode="two_step"))
    assert len(fake.calls) == 2


def test_grounding_is_fast_on_a_long_policy():
    import random
    import time

    from app.agents.reader import ungrounded_clause_ids
    from app.schemas import ClauseMap

    rng = random.Random(0)
    words = ["cover", "claim", "travel", "baggage", "medical", "delay", "policy", "insured", "trip", "excess"]
    pages = [Page(n, " ".join(rng.choice(words) for _ in range(500))) for n in range(1, 61)]
    clauses = []
    for i in range(300):
        page = pages[i % 60]
        start = rng.randrange(0, len(page.text) - 400)
        text = page.text[start:start + 300] + " slightly reworded"
        clauses.append({"id": f"c{i}", "section": "s", "page": page.number, "type": "benefit", "text": text})
    clause_map = ClauseMap(is_travel_policy=True, clauses=clauses)

    started = time.perf_counter()
    bad = ungrounded_clause_ids(clause_map, pages)
    assert time.perf_counter() - started < 5
    assert bad == []


def test_grounding_rejects_text_from_the_wrong_part_of_the_policy():
    from app.agents.reader import ungrounded_clause_ids
    from app.schemas import ClauseMap

    pages = [Page(1, "alpha beta gamma"), Page(2, "delta"), Page(3, "epsilon"), Page(4, "zeta"),
             Page(5, "the real clause text about lost passports and fees")]
    clause_map = ClauseMap(is_travel_policy=True, clauses=[
        {"id": "x", "section": "s", "page": 1, "type": "benefit", "text": "the real clause text about lost passport and fee"},
    ])
    assert ungrounded_clause_ids(clause_map, pages) == ["x"]
