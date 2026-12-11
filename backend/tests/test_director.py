import asyncio
import json

from app.agents.director import (
    conflict_question,
    direct_or_fallback,
    fallback_direction,
    salvage,
    shorten,
    unique_steps,
)
from app.llm import FakeLLM, InvalidOutput, LLMClient
from app.schemas import DirectorScenes, Scenario, Verdict, VerifiedScene
from tests.test_llm import make_settings

NOTE = "Summary table: S$600 per article (Plus). Clause text: S$700 for any article."


def test_a_conflict_question_naming_both_amounts_is_kept():
    question = "Your summary table says S$600 per article, but Section 19 says S$700. Which limit applies to my claim?"
    assert conflict_question(question, NOTE) == question


def test_a_conflict_question_missing_an_amount_is_rebuilt_from_the_note():
    question = conflict_question("Which baggage limit applies to my phone?", NOTE)
    assert "S$600" in question and "S$700" in question
    assert question.endswith("Which limit applies to my claim?")
    assert len(question) <= 200


# The two lawyers' claim steps from a recorded run (3e94b79dd679), where the Director failed twice
# and the fallback showed each step twice, cut off mid-word.
ADVOCATE_STEPS = ["Report the theft to the police within 24 hours of discovering it and get a written police report",
                  "Send original receipts and reports for every amount claimed",
                  "Tell the insurer about the claim within 30 days of returning to Singapore"]
INSURER_STEPS = ["Report any theft to the police within 24 hours of discovering it and get a written police report",
                 "Tell us about a claim within 30 days of returning to Singapore",
                 "Send original receipts and reports for every amount you claim"]


def lawyer(role, outcome, steps):
    return Verdict(role=role, outcome=outcome, citations=[{"clause_id": "4.1", "quote": "theft of"}],
                   reasoning="Because the clause says so.", conditions_to_claim=steps)


def scene(sid, outcome, title="Mobile phone stolen from a restaurant table"):
    sc = Scenario(id=sid, day=2, title=title, event="It happened.", why_likely="Common.", estimated_cost_sgd=1200,
                  clause_ids=["4.1"])
    return VerifiedScene(scenario=sc, outcome=outcome, advocate=lawyer("advocate", "partial", ADVOCATE_STEPS),
                         insurer=lawyer("insurer", "not_covered" if outcome == "disputed" else "partial", INSURER_STEPS),
                         verifier_notes=[])


def directed(sid, **extra):
    return {"scenario_id": sid, "background_id": "indoor", "pose": "worried", "props": ["phone"],
            "caption": "Your phone vanishes from the table", "do_now": ["Report the theft to police within 24 hours"],
            **extra}


def test_shorten_cuts_at_a_word_boundary():
    text = "Report the theft to the police within 24 hours of discovering it"
    short = shorten(text, 30)
    assert short == "Report the theft to the…"
    assert len(short) <= 30
    assert shorten("Short enough", 30) == "Short enough"


def test_unique_steps_drops_steps_worded_twice():
    steps = unique_steps(ADVOCATE_STEPS + INSURER_STEPS)
    assert steps == ADVOCATE_STEPS
    assert unique_steps(["Keep receipts", "Report the theft to police"]) == ["Keep receipts", "Report the theft to police"]


def test_fallback_steps_are_unique_and_cut_at_word_boundaries():
    steps = fallback_direction(scene("s2", "disputed"), "Niseko").do_now
    assert len(steps) == 3
    assert all(len(s) <= 60 for s in steps)
    assert steps[0] == "Report the theft to the police within 24 hours of…"


def test_invalid_director_answer_keeps_its_valid_fields_and_shortens_long_text():
    long_bubble = "The phone was in sight from the counter, so it was never unattended at all"
    first = {"scenes": [directed("s1", do_now=["Tell the insurer about the claim within 30 days of returning to Singapore"]),
                        directed("s2", do_now=[])]}
    second = {"scenes": [directed("s1"), directed("s2", do_now=[], dispute={
        "advocate_bubble": long_bubble, "insurer_bubble": "Left unattended, so excluded",
        "insurer_question": "Is a phone on my table unattended if I can see it from the counter?"})]}
    client = LLMClient(make_settings(), FakeLLM([first, second]))
    scenes = [scene("s1", "partial", "Bag damaged"), scene("s2", "disputed")]
    result = asyncio.run(direct_or_fallback(client, scenes, "Niseko"))

    s2 = result["s2"]
    assert (s2.background_id, s2.pose, s2.props, s2.caption) == ("indoor", "worried", ["phone"], "Your phone vanishes from the table")
    assert s2.dispute.advocate_bubble == "The phone was in sight from the counter, so it…"
    assert s2.dispute.insurer_bubble == "Left unattended, so excluded"
    assert result["s1"].background_id == "indoor"
    assert [e.outcome for e in client.trace.entries] == ["invalid", "invalid"]


def test_a_field_that_is_still_broken_falls_back_alone():
    answer = json.dumps({"scenes": [directed("s1", props="phone", caption="")]})
    vs = scene("s1", "partial", "Bag damaged")
    s1 = salvage(answer, [vs], "Niseko")["s1"]
    assert s1.props == [] and s1.caption == "Bag damaged"
    assert (s1.background_id, s1.pose) == ("indoor", "worried")


def test_an_unreadable_director_answer_falls_back_for_every_scene():
    assert salvage("not json", [scene("s1", "partial")], "Niseko") == {}
    client = LLMClient(make_settings(), FakeLLM(["not json", "still not json"]))
    result = asyncio.run(direct_or_fallback(client, [scene("s1", "partial", "Bag damaged")], "Niseko"))
    assert result["s1"].caption == "Bag damaged" and result["s1"].background_id == "city"


def test_invalid_output_carries_the_last_answer():
    client = LLMClient(make_settings(), FakeLLM(["{}", '{"scenes": 1}']))
    try:
        asyncio.run(client.call_json("director", "fast", "system", "user", DirectorScenes))
    except InvalidOutput as exc:
        assert exc.last_text == '{"scenes": 1}'
    else:
        raise AssertionError("expected InvalidOutput")
