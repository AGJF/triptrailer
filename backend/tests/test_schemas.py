import pytest
from pydantic import ValidationError

from app.schemas import (
    Clause,
    DirectorOutput,
    Scenario,
    ScenarioList,
    Verdict,
    VerifiedScene,
)


def make_clause(**overrides):
    data = {
        "id": "4.2",
        "section": "Travel Delay",
        "page": 3,
        "type": "benefit",
        "amount_sgd": 100,
        "amount_unit": "per 6 hours",
        "text": "We will pay $100 for every full 6 hours of delay.",
    }
    return Clause(**(data | overrides))


def make_scenario(**overrides):
    data = {
        "id": "s1",
        "day": 1,
        "title": "Flight delayed 9 hours",
        "event": "Your flight to Tokyo is delayed by a technical fault.",
        "why_likely": "Winter storms often delay flights.",
        "estimated_cost_sgd": 150,
        "clause_ids": ["4.2"],
    }
    return Scenario(**(data | overrides))


def make_verdict(**overrides):
    data = {
        "role": "advocate",
        "outcome": "partial",
        "claimed_payout_sgd": 100,
        "citations": [{"clause_id": "4.2", "quote": "We will pay $100"}],
        "reasoning": "One full 6-hour block of delay is covered.",
        "conditions_to_claim": ["Get a delay letter from the airline"],
    }
    return Verdict(**(data | overrides))


def test_valid_clause_parses():
    assert make_clause().id == "4.2"


def test_clause_rejects_unknown_type():
    with pytest.raises(ValidationError):
        make_clause(type="bonus")


def test_clause_rejects_negative_amount():
    with pytest.raises(ValidationError):
        make_clause(amount_sgd=-1)


def test_scenario_needs_at_least_one_clause():
    with pytest.raises(ValidationError):
        make_scenario(clause_ids=[])


def test_scenario_list_needs_four_to_six():
    with pytest.raises(ValidationError):
        ScenarioList(scenarios=[make_scenario()])


def test_valid_verdict_parses():
    assert make_verdict().outcome == "partial"


def test_verdict_needs_a_citation():
    with pytest.raises(ValidationError):
        make_verdict(citations=[])


def test_lawyer_cannot_answer_unclear():
    with pytest.raises(ValidationError):
        make_verdict(outcome="unclear")


def test_invalid_is_not_a_scene_status():
    with pytest.raises(ValidationError):
        VerifiedScene(
            scenario=make_scenario(),
            status="invalid",
            final_outcome="covered",
        )


def test_director_caption_limited_to_60_chars():
    with pytest.raises(ValidationError):
        DirectorOutput(
            background_id="city",
            pose="standing",
            setting="Day 1 · Tokyo",
            caption="x" * 61,
        )


def test_director_accepts_unknown_kit_ids():
    output = DirectorOutput(
        background_id="volcano",
        pose="surfing",
        setting="Day 1 · Tokyo",
        caption="Flight delayed",
    )
    assert output.background_id == "volcano"
