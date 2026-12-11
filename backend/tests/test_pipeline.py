import asyncio
import hashlib
import json
import re
from pathlib import Path

from app.agents.lawyers import clauses_for, format_clause, policy_has_add_ons, trip_for_lawyers
from app.agents.scriptwriter import write_scenarios
from app.llm import OVERLOADED_MESSAGE, FakeLLM, LLMClient, TransientError
from app.pipeline import run_pipeline
from app.prompt_loader import load_prompt
from app.schemas import ClauseMap, Scenario, TripProfile
from tests.test_llm import make_settings

DEMOSURE = Path(__file__).resolve().parents[2] / "data" / "demo_policy" / "demosure.pdf"

TEXT_MAP = {"policy_name": "DemoSure", "clauses": [
    {"id": "def-1.4", "section": "Public transport", "page": 1, "type": "definition",
     "text": '"Public transport" means any licensed bus, train, ferry, taxi or commercial flight operating to a published timetable.'},
    {"id": "2.1", "section": "Medical expenses overseas", "page": 1, "type": "benefit",
     "text": "We will pay the medical expenses charged by a licensed hospital or doctor overseas for an injury or illness that happens during the trip, up to $200,000."},
    {"id": "2.2", "section": "Medical expenses overseas", "page": 1, "type": "limit",
     "text": "You must pay the first $100 of each claim under this section (the excess)."},
    {"id": "6.1", "section": "Winter sports", "page": 2, "type": "benefit",
     "text": "We will cover skiing and snowboarding on marked trails within resort boundaries."},
    {"id": "7.3", "section": "General exclusions", "page": 2, "type": "exclusion",
     "text": "We will not pay any claim arising while you are under the influence of alcohol or drugs not prescribed by a doctor."},
]}
NUMBERS = {"clauses": [{"id": "2.1", "max_sgd": 200000, "excess_sgd": 100}, {"id": "2.2", "excess_sgd": 100}]}
TRIP = {"destination": "Niseko", "duration_days": 7, "travellers": [{"relation": "self", "age": 30}],
        "activities": ["skiing"], "add_ons": [], "notes": ""}


def scenario(sid, title, ids, cost=1500):
    return {"id": sid, "day": 2, "title": title, "event": f"{title} happened.", "why_likely": "Common.",
            "estimated_cost_sgd": cost, "traveller_age": 30, "duration_hours": None, "clause_ids": ids}


SCENARIOS = {"scenarios": [
    scenario("s1", "Sprained ankle on a walk", ["2.1", "2.2"]),
    scenario("s2", "Fall between two ski runs", ["6.1", "2.1"]),
    scenario("s3", "Slip after one beer", ["7.3", "2.1"]),
    scenario("s4", "Knee injury on the slopes", ["6.1", "2.1"]),
]}
MEDICAL_QUOTE = "We will pay the medical expenses charged by a licensed hospital or doctor overseas"


def verdict(role, outcome, cites, **extra):
    return {"role": role, "outcome": outcome, "claimed_payout_sgd": None,
            "citations": [{"clause_id": c, "quote": q} for c, q in cites],
            "reasoning": "Because the clause says so.", "conditions_to_claim": ["Keep all original medical receipts"],
            "depends_on": None, "wording_unclear": False, **extra}


class Responder:
    """Answers each agent by its system prompt, and each lawyer by the scenario id in its prompt."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def __call__(self, system: str, user: str):
        agent = system.splitlines()[0]
        sid = (re.search(r'"id": "(s\d)"', user) or [None, None])[1]
        self.calls.append((agent, sid or ""))
        if agent == "# Reader: text pass":
            return TEXT_MAP
        if agent == "# Reader: numbers pass":
            return NUMBERS
        if agent == "# Trip parser":
            return TRIP
        if agent == "# Scriptwriter":
            return SCENARIOS
        if agent == "# Director":
            ids = re.findall(r'"scenario_id": "(s\d)"', user)
            return {"scenes": [
                {"scenario_id": i, "background_id": "ski_slope", "pose": "hurt", "props": [],
                 "caption": f"Scene {i}", "do_now": ["Keep all original medical receipts"],
                 "dispute": {"advocate_bubble": "Inside the resort", "insurer_bubble": "Not on a marked run",
                             "insurer_question": "Is the area between two marked runs covered?"}}
                for i in ids if i != "s3"]}
        role = "advocate" if "advocate" in agent else "insurer"
        retried = "rejected your previous answer" in user
        if sid == "s1":
            if role == "advocate" and not retried:
                return verdict(role, "covered", [("9.9", "We pay everything")])
            return verdict(role, "covered", [("2.1", MEDICAL_QUOTE)])
        if sid == "s2":
            outcome = "covered" if role == "advocate" else "not_covered"
            return verdict(role, outcome, [("6.1", "on marked trails within resort boundaries")])
        if sid == "s3":
            return verdict(role, "covered", [("2.1", MEDICAL_QUOTE)], depends_on="How much had you drunk?")
        raise TransientError("503 high demand")


async def _no_sleep(seconds):
    return None


def run(tmp_path, trip_text="Skiing in Niseko for a week"):
    responder = Responder()
    client = LLMClient(make_settings(), FakeLLM(responder=responder), sleep=_no_sleep)
    events = asyncio.run(_collect(run_pipeline(client, DEMOSURE.read_bytes(), "", trip_text, cache_dir=tmp_path)))
    return events, responder


async def _collect(stream):
    return [event async for event in stream]


def test_full_run_ends_with_done_and_all_scenes(tmp_path):
    events, _ = run(tmp_path)
    assert events[-1]["type"] == "done"
    scenes = {s["scenario_id"]: s for s in events[-1]["result"]["scenes"]}
    assert scenes["s1"]["outcome"] == "covered"
    assert scenes["s1"]["money"]["insurer_pays_sgd"] == 1400
    assert scenes["s1"]["clauses"][0]["page"] == 1
    assert scenes["s2"]["outcome"] == "disputed"
    assert scenes["s2"]["dispute"]["insurer_question"]
    assert scenes["s3"]["outcome"] == "depends"
    assert scenes["s3"]["depends_on"] == "How much had you drunk?"


def test_result_records_the_policy_pdf_hash(tmp_path):
    events, _ = run(tmp_path)
    assert events[-1]["result"]["pdf_sha256"] == hashlib.sha256(DEMOSURE.read_bytes()).hexdigest()


def test_invalid_citation_emits_retry_and_recovers(tmp_path):
    events, responder = run(tmp_path)
    retries = [e for e in events if e["type"] == "retry" and e.get("problems")]
    assert [(e["scenario_id"], e["role"]) for e in retries] == [("s1", "advocate")]
    assert "9.9" in retries[0]["problems"][0]
    assert sum(1 for agent, sid in responder.calls if "advocate" in agent and sid == "s1") == 2


def test_failing_scenario_is_incomplete_and_others_still_play(tmp_path):
    events, _ = run(tmp_path)
    scenes = {s["scenario_id"]: s for s in events[-1]["result"]["scenes"]}
    assert scenes["s4"]["outcome"] == "incomplete"
    assert scenes["s4"]["do_now"] == []
    assert len(scenes) == 4


def test_director_gap_is_filled_by_code(tmp_path):
    events, _ = run(tmp_path)
    s3 = next(s for s in events[-1]["result"]["scenes"] if s["scenario_id"] == "s3")
    assert s3["caption"] == "Slip after one beer"


def test_stages_are_announced_in_order(tmp_path):
    events, _ = run(tmp_path)
    done = [e["stage"] for e in events if e["type"] == "stage_done"]
    assert done.index("scriptwriter") < done.index("debates") < done.index("verifier") < done.index("director")
    assert {"reader", "trip_parser"} <= set(done)
    assert all(e["mode"] == "live" for e in events)


def test_empty_trip_text_ends_with_friendly_error(tmp_path):
    events, _ = run(tmp_path, trip_text="   ")
    assert events[-1]["type"] == "error"
    assert "describe your trip" in events[-1]["message"]


def test_lawyer_prompt_fills_role_and_keeps_json_braces():
    system = load_prompt("lawyer").replace("{role}", "insurer")
    assert "# Lawyer (insurer)" in system
    assert "{role}" not in system
    assert '"citations": [{"clause_id"' in system


def test_lawyers_see_scenario_clauses_plus_definitions_and_general_exclusions():
    clause_map = ClauseMap(is_travel_policy=True, clauses=TEXT_MAP["clauses"])
    sc = Scenario(**scenario("s1", "Ankle", ["2.1"]))
    ids = [c.id for c in clauses_for(sc, clause_map)]
    assert ids == ["def-1.4", "2.1", "7.3"]
    assert "excess 100" in format_clause(clause_map.get("2.1").model_copy(update={"excess_sgd": 100}))


def test_lawyers_see_claim_conditions_but_not_pre_existing_condition_sections():
    extra = [
        {"id": "8.3", "section": "Claim conditions", "page": 2, "type": "condition",
         "text": "Medical treatment costing more than $2,000 must be approved in advance by our 24-hour assistance line, except in an emergency."},
        {"id": "9.1", "section": "Optional Cover: Pre-existing Medical Conditions", "page": 3, "type": "benefit",
         "text": "We will pay medical expenses for a pre-existing condition if you bought this optional cover."},
    ]
    clause_map = ClauseMap(is_travel_policy=True, clauses=TEXT_MAP["clauses"] + extra)
    sc = Scenario(**scenario("s1", "Hospital", ["2.1"]))
    ids = [c.id for c in clauses_for(sc, clause_map)]
    assert ids == ["def-1.4", "2.1", "7.3", "8.3"]


def test_scriptwriter_drops_unknown_clause_ids():
    clause_map = ClauseMap(is_travel_policy=True, clauses=TEXT_MAP["clauses"])
    answer = {"scenarios": [scenario("s1", "Ankle", ["2.1", "99.9"]), scenario("s2", "Ghost", ["99.9"]),
                            scenario("s3", "Ski", ["6.1"]), scenario("s4", "Beer", ["7.3"])]}
    client = LLMClient(make_settings(), FakeLLM([answer]))
    result = asyncio.run(write_scenarios(client, TripProfile(**TRIP), clause_map))
    assert [(s.id, s.clause_ids) for s in result] == [("s1", ["2.1"]), ("s3", ["6.1"]), ("s4", ["7.3"])]


def test_setting_is_built_in_code(tmp_path):
    events, _ = run(tmp_path)
    s1 = next(s for s in events[-1]["result"]["scenes"] if s["scenario_id"] == "s1")
    assert s1["setting"] == "Day 2 · Niseko"


def test_incomplete_scene_says_why(tmp_path):
    events, _ = run(tmp_path)
    s4 = next(s for s in events[-1]["result"]["scenes"] if s["scenario_id"] == "s4")
    assert any("advocate agent failed" in n for n in s4["notes"])


def test_lawyers_do_not_see_add_ons_when_the_policy_has_none():
    demosure = ClauseMap(is_travel_policy=True, clauses=TEXT_MAP["clauses"])
    assert not policy_has_add_ons(demosure)
    assert "add_ons" not in trip_for_lawyers(TripProfile(**TRIP), demosure)


def test_lawyers_see_add_ons_when_the_policy_sells_them():
    with_add_on = ClauseMap(is_travel_policy=True, clauses=[*TEXT_MAP["clauses"], {
        "id": "Section 28", "section": "Optional Cover: Winter Sports", "page": 38, "type": "benefit",
        "text": "This section is applicable only when this cover is included as indicated in Your Schedule."}])
    assert policy_has_add_ons(with_add_on)
    assert '"add_ons"' in trip_for_lawyers(TripProfile(**TRIP), with_add_on)


def run_with_fault(tmp_path, fault):
    import dataclasses

    responder = Responder()
    settings = dataclasses.replace(make_settings(), force_fault=fault)
    client = LLMClient(settings, FakeLLM(responder=responder), sleep=_no_sleep)
    events = asyncio.run(_collect(run_pipeline(client, DEMOSURE.read_bytes(), "", "Skiing", cache_dir=tmp_path)))
    scenes = {s["scenario_id"]: s for s in events[-1]["result"]["scenes"]}
    return events, scenes


def test_injected_bad_citation_is_caught_and_recovered(tmp_path):
    events, scenes = run_with_fault(tmp_path, "bad_citation")
    retry = next(e for e in events if e["type"] == "retry" and e.get("problems"))
    assert (retry["scenario_id"], retry["role"]) == ("s1", "advocate")
    assert "9.9" in retry["problems"][0]
    assert scenes["s1"]["outcome"] == "covered"
    assert scenes["s1"]["citation_fixes"] == [{"role": "advocate", "clause_id": "9.9", "problem": "no_such_clause"}]
    assert scenes["s2"]["citation_fixes"] == []


def test_scenes_carry_their_day_and_clause_types_for_the_player(tmp_path):
    _, scenes = run_with_fault(tmp_path, "")
    assert scenes["s1"]["day"] == 2
    assert scenes["s1"]["clauses"] and all(c["type"] for c in scenes["s1"]["clauses"])


def test_injected_bad_citation_twice_becomes_unverified(tmp_path):
    _, scenes = run_with_fault(tmp_path, "bad_citation_twice")
    assert scenes["s1"]["outcome"] == "unverified"
    assert scenes["s1"]["unverified_reason"] == "citation"
    assert scenes["s1"]["citation_fixes"]
    assert any("9.9" in n for n in scenes["s1"]["notes"])


def test_injected_timeout_makes_only_that_scene_incomplete(tmp_path):
    _, scenes = run_with_fault(tmp_path, "timeout")
    assert scenes["s1"]["outcome"] == "incomplete"
    assert scenes["s2"]["outcome"] == "disputed"


def test_overload_error_says_what_happened_and_what_to_do(tmp_path):
    class Overloaded(Responder):
        def __call__(self, system, user):
            if system.splitlines()[0] == "# Trip parser":
                raise TransientError("503 high demand")
            return super().__call__(system, user)

    client = LLMClient(make_settings(), FakeLLM(responder=Overloaded()), sleep=_no_sleep)
    events = asyncio.run(_collect(run_pipeline(client, DEMOSURE.read_bytes(), "", "Skiing", cache_dir=tmp_path)))
    assert events[-1]["type"] == "error"
    assert "overloaded" in events[-1]["message"] and "Retrying" not in events[-1]["message"]


def test_cached_reader_is_reported_so_the_crew_roll_can_say_why_it_made_no_call(tmp_path):
    first, _ = run(tmp_path)
    assert first[-1]["result"]["cached"] == []
    second, _ = run(tmp_path)
    result = second[-1]["result"]
    assert result["cached"] == ["reader", "reader_numbers"]
    assert "reader" not in result["trace_by_role"]


def test_trace_by_role_names_the_model_used(tmp_path):
    events, _ = run(tmp_path)
    roles = events[-1]["result"]["trace_by_role"]
    assert roles["advocate"]["models"] and roles["insurer"]["models"]


def test_a_busy_model_shows_retrying_then_the_run_carries_on(tmp_path):
    class BusyOnce(Responder):
        busy = True

        def __call__(self, system, user):
            if system.splitlines()[0] == "# Trip parser" and self.busy:
                self.busy = False
                raise TransientError("HTTP 503: This model is currently experiencing high demand.")
            return super().__call__(system, user)

    client = LLMClient(make_settings(), FakeLLM(responder=BusyOnce()), sleep=_no_sleep)
    events = asyncio.run(_collect(run_pipeline(client, DEMOSURE.read_bytes(), "", "Skiing", cache_dir=tmp_path)))
    busy = [e for e in events if e["type"] == "retry" and e.get("kind") == "busy" and e["role"] == "trip_parser"]
    assert len(busy) == 1
    assert busy[0]["stage"] == "trip_parser"
    assert busy[0]["message"] == "Gemini is busy right now, retrying…"
    assert events[-1]["type"] == "done"


def test_a_run_that_stays_busy_ends_with_the_overloaded_message(tmp_path):
    client = LLMClient(make_settings(), FakeLLM(responder=lambda *_: TransientError("503")), sleep=_no_sleep)
    events = asyncio.run(_collect(run_pipeline(client, DEMOSURE.read_bytes(), "", "Skiing in Niseko", cache_dir=tmp_path)))
    assert events[-1]["type"] == "error"
    assert events[-1]["message"] == OVERLOADED_MESSAGE
