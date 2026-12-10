import pytest
from pydantic import ValidationError

from app.schemas import (
    Clause,
    ClauseMap,
    PolicyPlans,
    TripProfile,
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


def test_policy_plans_lists_detected_names():
    plans = PolicyPlans(is_travel_policy=True, plans=["Lite", "Plus", "Prestige"])
    assert plans.plans[0] == "Lite"


def test_clause_map_records_assumed_plan():
    clause_map = ClauseMap(is_travel_policy=True, plan="Lite", plan_assumed=True, clauses=[make_clause()])
    assert clause_map.plan_assumed is True


def test_trip_profile_add_ons_default_empty():
    trip = TripProfile(destination="Niseko", duration_days=7, travellers=[{"age": 30}])
    assert trip.add_ons == []


def test_clause_defaults_to_covered_on_plan():
    assert make_clause().not_covered_on_plan is False


def test_clause_carries_age_limits():
    clause = make_clause(max_sgd=500000, age_limits={"adult_under_70": 500000, "adult_70_plus": 100000, "child": 150000})
    assert clause.age_limits.adult_70_plus == 100000
    assert make_clause().age_limits is None


def test_scenario_records_whose_scene_it_is():
    assert make_scenario(traveller_age=66).traveller_age == 66
    assert make_scenario().traveller_age is None
    with pytest.raises(ValidationError):
        make_scenario(traveller_age=200)


def test_clause_carries_conflict_note():
    clause = make_clause(conflict_note="Summary table: S$600 per article (Plus). Clause text: S$700 for any article.")
    assert "S$700" in clause.conflict_note
    assert make_clause().conflict_note is None


def test_clause_map_rejects_duplicate_ids():
    with pytest.raises(ValidationError, match="4.2"):
        ClauseMap(is_travel_policy=True, clauses=[make_clause(), make_clause()])


def test_clause_map_finds_clause_by_id():
    clause_map = ClauseMap(is_travel_policy=True, clauses=[make_clause(), make_clause(id="4.3")])
    assert clause_map.get("4.3").id == "4.3"
    assert clause_map.get("9.9") is None


def test_valid_clause_parses():
    assert make_clause().id == "4.2"


def test_clause_rejects_unknown_type():
    with pytest.raises(ValidationError):
        make_clause(type="bonus")


def test_clause_rejects_negative_amount():
    with pytest.raises(ValidationError):
        make_clause(amount_sgd=-1)


def test_clause_accepts_time_based_benefit():
    clause = make_clause(per_hours=6, max_sgd=1000)
    assert clause.per_hours == 6
    assert clause.max_sgd == 1000


def test_clause_rejects_zero_hour_blocks():
    with pytest.raises(ValidationError):
        make_clause(per_hours=0)


def test_scenario_accepts_duration_hours():
    assert make_scenario(duration_hours=48).duration_hours == 48


def test_scenario_rejects_negative_delay():
    with pytest.raises(ValidationError):
        make_scenario(duration_hours=-1)


def test_scenario_needs_at_least_one_clause():
    with pytest.raises(ValidationError):
        make_scenario(clause_ids=[])


def test_scenario_list_needs_at_least_four():
    with pytest.raises(ValidationError):
        ScenarioList(scenarios=[make_scenario(id=f"s{i}") for i in range(3)])


def test_scenario_list_keeps_first_six_in_order():
    scenarios = [make_scenario(id=f"s{i}") for i in range(8)]
    kept = ScenarioList(scenarios=scenarios).scenarios
    assert [s.id for s in kept] == ["s0", "s1", "s2", "s3", "s4", "s5"]


def test_valid_verdict_parses():
    assert make_verdict().outcome == "partial"


def test_verdict_needs_a_citation():
    with pytest.raises(ValidationError):
        make_verdict(citations=[])


def test_lawyer_cannot_answer_unclear():
    with pytest.raises(ValidationError):
        make_verdict(outcome="unclear")


def test_lawyer_can_flag_uncertainty_while_picking_a_side():
    verdict = make_verdict(
        outcome="covered",
        depends_on="were you on a marked trail?",
        wording_unclear=True,
    )
    assert verdict.outcome == "covered"
    assert verdict.wording_unclear is True


def test_lawyer_flags_default_to_no_uncertainty():
    verdict = make_verdict()
    assert verdict.depends_on is None
    assert verdict.wording_unclear is False


@pytest.mark.parametrize(
    "outcome",
    ["covered", "partial", "not_covered", "depends", "disputed", "vague", "unverified", "incomplete"],
)
def test_scene_accepts_all_eight_outcomes(outcome):
    scene = VerifiedScene(scenario=make_scenario(), outcome=outcome)
    assert scene.outcome == outcome


def test_invalid_is_not_a_scene_outcome():
    with pytest.raises(ValidationError):
        VerifiedScene(scenario=make_scenario(), outcome="invalid")


def test_director_caption_limited_to_60_chars():
    with pytest.raises(ValidationError):
        DirectorOutput(
            scenario_id="s1",
            background_id="city",
            pose="standing",
            setting="Day 1 · Tokyo",
            caption="x" * 61,
        )


def test_director_accepts_unknown_kit_ids():
    output = DirectorOutput(
        scenario_id="s1",
        background_id="volcano",
        pose="surfing",
        setting="Day 1 · Tokyo",
        caption="Flight delayed",
    )
    assert output.background_id == "volcano"



def test_a_scene_recorded_before_citation_fixes_and_unverified_reason_still_loads():
    from app.schemas import Scene

    old = {
        "scenario_id": "s1", "outcome": "covered", "background_id": "city", "pose": "standing", "props": [],
        "setting": "Day 3 · Niseko", "caption": "You hurt your knee skiing",
        "money": {"estimated_cost_sgd": 800, "insurer_pays_sgd": 700, "you_pay_sgd": 100, "excess_sgd": 100},
        "clauses": [], "do_now": [], "notes": ["You pay $100 excess."],
    }
    scene = Scene.model_validate(old)
    assert scene.citation_fixes == [] and scene.unverified_reason is None


def test_text_citation_fixes_from_older_runs_are_rebuilt():
    from app.schemas import Scene

    old = {
        "scenario_id": "s1", "outcome": "covered", "background_id": "city", "pose": "standing", "props": [],
        "setting": "Day 3 · Niseko", "caption": "You hurt your knee skiing",
        "money": {"estimated_cost_sgd": 800, "insurer_pays_sgd": 700, "you_pay_sgd": 100},
        "clauses": [{"id": "2.1", "section": "Medical", "page": 1, "text": "t", "quote": "t"}], "do_now": [],
        "citation_fixes": ["advocate: advocate: clause 9.9 does not exist in this policy",
                           "insurer: quote not found in clause 2.1", "something unrecognised"],
    }
    scene = Scene.model_validate(old)
    assert [(f.role, f.clause_id, f.problem) for f in scene.citation_fixes] == [
        ("advocate", "9.9", "no_such_clause"), ("insurer", "2.1", "quote_not_found")]
    assert scene.day is None and scene.clauses[0].type is None
