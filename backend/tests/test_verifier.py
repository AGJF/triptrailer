"""Verifier tests, written before the implementation.

Expected values come from the policy wordings and the decisions in docs/decisions.md, not from
the code. Each test states the clause numbers it relies on so they can be checked against the PDF.
"""

import pytest

from app.agents.verifier import check_citations, verify_scene
from app.schemas import Clause, ClauseMap, Scenario, Verdict

# Clauses (numbers as the Reader stores them for the chosen plan)

DEMOSURE = ClauseMap(is_travel_policy=True, policy_name="DemoSure", plan=None, clauses=[
    Clause(id="2.1", section="Medical expenses overseas", page=1, type="benefit", max_sgd=200_000, excess_sgd=100,
           text="We will pay the medical expenses charged by a licensed hospital or doctor overseas for an injury or "
                "illness that happens during the trip, up to $200,000."),
    Clause(id="3.1", section="Travel delay", page=1, type="benefit", amount_sgd=100, per_hours=6, max_sgd=1000,
           text="If your scheduled public transport is delayed by at least 6 hours because of a strike, bad weather or "
                "mechanical breakdown, we will pay $100 for every full 6 hours of delay, up to $1,000."),
    Clause(id="4.1", section="Baggage", page=1, type="benefit", amount_sgd=500, max_sgd=3000,
           text="We will pay for loss of, theft of or damage to your baggage and personal belongings during the trip, "
                "up to $3,000 in total and up to $500 for any one item, pair or set."),
    Clause(id="4.2", section="Baggage", page=2, type="limit",
           text="We may reduce the amount we pay to reflect wear and tear, as we consider appropriate."),
    Clause(id="5.1", section="Trip cancellation", page=2, type="benefit", max_sgd=5000,
           text="We will pay your unused travel and accommodation costs that cannot be refunded, up to $5,000."),
    Clause(id="x.1", section="Synthetic: benefit with no numbers", page=2, type="benefit",
           text="We will pay reasonable costs to rebook your trip."),
    Clause(id="7.1", section="General exclusions", page=2, type="exclusion",
           text="We will not pay any claim arising from a pre-existing condition."),
    Clause(id="9.1", section="Medical", page=2, type="benefit", max_sgd=2000, excess_sgd=100,
           text="We will pay outpatient treatment up to $2,000."),
])

SINGLIFE_PLUS = ClauseMap(is_travel_policy=True, policy_name="Singlife Travel", plan="Plus", clauses=[
    Clause(id="Section 19-benefit-1", section="Loss or Damage of Baggage", page=32, type="benefit", max_sgd=5000,
           conflict_note="Summary table: S$600 per article (Plus). Clause text: S$700 for any article.",
           text="We will cover You for loss, theft or Accidental damage to Your personal belongings or baggage during "
                "Your Trip, up to $$1,000 for laptop and up to S$700 for any article"),
    Clause(id="Section 22-benefit-1", section="Unauthorised Use of Credit Card", page=35, type="benefit",
           not_covered_on_plan=True,
           text="if You suffer financial loss as a direct result of the fraudulent use of Your credit card(s) following "
                "its loss arising out of robbery, burglary or theft during Your Trip, We will pay for such unauthorised "
                "transactions."),
])

FWD_BUSINESS = ClauseMap(is_travel_policy=True, policy_name="FWD Travel", plan="Business", clauses=[
    Clause(id="travel-delay", section="Travel delay", page=14, type="benefit", amount_sgd=50, per_hours=3, max_sgd=800,
           text="Depending on your selected plan, we will pay this benefit for each interval of 3 or 6 continuous "
                "hours your trip is delayed due to: your scheduled public transport being delayed"),
    Clause(id="baggage", section="Theft of or damage to baggage or personal belongings", page=16, type="benefit",
           max_sgd=5000,
           limits_note="Per-item limits vary by item type: laptop / tablet S$1,000 total, mobile phone S$500 total, "
                       "jewellery S$500 total, all other items S$500 each.",
           text="baggage or personal belongings are stolen or accidentally damaged"),
    Clause(id="medical-overseas", section="Medical expenses incurred overseas", page=21, type="benefit",
           max_sgd=500_000, age_limits={"adult_under_70": 500_000, "adult_70_plus": 100_000, "child": 150_000},
           text="as a result of that illness or injury, need to get medically necessary treatment there."),
])


# Builders


def scenario(cost: float, age: int | None = None, hours: float | None = None, clause_ids=("2.1",)) -> Scenario:
    return Scenario(id="s1", title="Test", event="Something happened.", why_likely="Common.",
                    estimated_cost_sgd=cost, traveller_age=age, duration_hours=hours, clause_ids=list(clause_ids))


def verdict(role: str, outcome: str, cites: list[tuple[str, str]], payout: float | None = None,
            depends_on: str | None = None, unclear: bool = False) -> Verdict:
    return Verdict(role=role, outcome=outcome, claimed_payout_sgd=payout,
                   citations=[{"clause_id": cid, "quote": quote} for cid, quote in cites],
                   reasoning="Because the clause says so.", depends_on=depends_on, wording_unclear=unclear)


MEDICAL = [("2.1", "We will pay the medical expenses charged by a licensed hospital or doctor overseas")]


def both(outcome: str, cites, payout=None, **flags):
    return verdict("advocate", outcome, cites, payout, **flags), verdict("insurer", outcome, cites, payout, **flags)


# Citation checks (rules 1 and 2)


def test_citation_to_missing_clause_is_invalid():
    problems = check_citations(verdict("advocate", "covered", [("9.9", "We will pay everything")]), DEMOSURE)
    assert [(p.role, p.clause_id, p.problem) for p in problems] == [("advocate", "9.9", "no_such_clause")]
    assert "9.9" in problems[0].message


def test_reworded_quote_is_invalid():
    problems = check_citations(verdict("advocate", "covered", [("2.1", "The insurer covers all doctor bills abroad")]), DEMOSURE)
    assert [(p.clause_id, p.problem) for p in problems] == [("2.1", "quote_not_found")]


def test_quote_survives_pdf_artefacts_and_partial_sentence():
    quote = "reﬂect wear and tear,\nas we consider “appropriate”"
    assert check_citations(verdict("insurer", "partial", [("4.2", quote)]), DEMOSURE) == []
    assert check_citations(verdict("advocate", "covered", [("3.1", "$100 for every full 6 hours of delay")]), DEMOSURE) == []


# Rule order 1 to 5


def test_missing_lawyer_answer_is_incomplete():
    adv = verdict("advocate", "covered", MEDICAL)
    scene = verify_scene(scenario(1500), adv, None, DEMOSURE)
    assert scene.outcome == "incomplete"
    assert scene.payout_sgd is None


def test_invalid_citation_after_retry_is_unverified():
    adv, ins = verdict("advocate", "covered", [("9.9", "made up")]), verdict("insurer", "covered", MEDICAL)
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.unverified_reason) == ("unverified", "citation")
    assert scene.verifier_notes == [
        "The advocate cited clause 9.9, which is not in your policy, even after a retry, so this answer is hidden."]


def test_both_flag_vague_wording():
    adv, ins = both("partial", [("4.2", "as we consider appropriate")], unclear=True)
    scene = verify_scene(scenario(300, clause_ids=["4.1", "4.2"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.label) == ("vague", "Vague policy")
    assert scene.payout_sgd is None


def test_one_lawyer_flagging_vague_is_not_enough():
    adv = verdict("advocate", "covered", MEDICAL, unclear=True)
    ins = verdict("insurer", "covered", MEDICAL)
    assert verify_scene(scenario(1500), adv, ins, DEMOSURE).outcome != "vague"


def test_singlife_s19_contradiction_is_vague_with_both_numbers():
    cites = [("Section 19-benefit-1", "up to S$700 for any article")]
    adv, ins = both("partial", cites)
    scene = verify_scene(scenario(1200, clause_ids=["Section 19-benefit-1"]), adv, ins, SINGLIFE_PLUS)
    assert (scene.outcome, scene.label) == ("vague", "Policy gives two different limits")
    assert scene.payout_sgd is None
    assert any("S$600" in n and "S$700" in n for n in scene.verifier_notes)
    assert scene.verifier_notes[0].startswith("Section 19: ")


def test_lawyers_disagree_is_disputed():
    adv = verdict("advocate", "covered", MEDICAL)
    ins = verdict("insurer", "not_covered", [("7.1", "We will not pay any claim arising from a pre-existing condition.")])
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert scene.outcome == "disputed"
    assert scene.payout_sgd is None


def test_vague_beats_disputed_when_both_flag_the_wording():
    adv = verdict("advocate", "covered", MEDICAL, unclear=True)
    ins = verdict("insurer", "not_covered", [("7.1", "arising from a pre-existing condition")], unclear=True)
    assert verify_scene(scenario(1500), adv, ins, DEMOSURE).outcome == "vague"


def test_covered_vs_partial_is_agreement_and_code_picks_the_label():
    # D19: lawyers decide whether the policy pays; the code decides how much (D7).
    adv = verdict("advocate", "covered", MEDICAL, payout=1400)
    ins = verdict("insurer", "partial", MEDICAL, payout=1400)
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd) == ("covered", 1400)
    assert any("You pay $100 excess" in n for n in scene.verifier_notes)


def test_covered_vs_partial_without_computable_payout_keeps_the_cautious_label():
    cites = [("x.1", "We will pay reasonable costs to rebook your trip.")]
    adv, ins = verdict("advocate", "covered", cites), verdict("insurer", "partial", cites)
    scene = verify_scene(scenario(900, clause_ids=["x.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd) == ("partial", None)


def test_agreed_but_depends_on_a_fact():
    adv, ins = both("covered", MEDICAL, depends_on="Were you treated for asthma in the last 12 months?")
    assert verify_scene(scenario(1500), adv, ins, DEMOSURE).outcome == "depends"


def test_depends_works_out_the_payout_if_the_answer_is_yes():
    adv, ins = both("covered", MEDICAL, depends_on="Were you treated for asthma in the last 12 months?")
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert scene.outcome == "depends"
    assert scene.payout_sgd is None and scene.you_pay_sgd is None
    assert (scene.if_yes.outcome, scene.if_yes.payout_sgd, scene.if_yes.you_pay_sgd) == ("covered", 1400, 100)


def test_depends_if_yes_label_comes_from_the_payout_not_the_lawyers():
    cites = [("9.1", "We will pay outpatient treatment up to $2,000.")]
    adv, ins = both("covered", cites, depends_on="Were you on a marked trail?")
    scene = verify_scene(scenario(2500, clause_ids=["9.1"]), adv, ins, DEMOSURE)
    assert (scene.if_yes.outcome, scene.if_yes.payout_sgd, scene.if_yes.you_pay_sgd) == ("partial", 2000, 500)


def test_depends_without_a_computable_payout_keeps_the_cautious_label():
    cites = [("baggage", "baggage or personal belongings are stolen or accidentally damaged")]
    adv = verdict("advocate", "covered", cites, depends_on="Was the phone with you when it was taken?")
    ins = verdict("insurer", "partial", cites, depends_on="Was the phone with you when it was taken?")
    scene = verify_scene(scenario(1400, age=30, clause_ids=["baggage"]), adv, ins, FWD_BUSINESS)
    assert scene.outcome == "depends"
    assert (scene.if_yes.outcome, scene.if_yes.payout_sgd) == ("partial", None)
    assert scene.verifier_notes == []


def test_disputed_beats_depends():
    adv = verdict("advocate", "covered", MEDICAL, depends_on="Were you on a marked trail?")
    ins = verdict("insurer", "not_covered", [("7.1", "arising from a pre-existing condition")])
    assert verify_scene(scenario(1500), adv, ins, DEMOSURE).outcome == "disputed"


# Rules 6 to 8


def test_fwd_phone_theft_with_item_type_limits_has_no_computed_payout():
    cites = [("baggage", "baggage or personal belongings are stolen or accidentally damaged")]
    adv, ins = both("partial", cites, payout=500)
    scene = verify_scene(scenario(1400, age=30, clause_ids=["baggage"]), adv, ins, FWD_BUSINESS)
    assert scene.outcome == "partial"
    assert scene.payout_sgd is None
    assert any("Limit depends on item type" in n for n in scene.verifier_notes)


def test_not_covered_on_plan_wins_even_if_lawyers_say_covered():
    cites = [("Section 22-benefit-1", "We will pay for such unauthorised transactions.")]
    adv, ins = both("covered", cites, payout=800)
    scene = verify_scene(scenario(800, clause_ids=["Section 22-benefit-1"]), adv, ins, SINGLIFE_PLUS)
    assert scene.outcome == "not_covered"
    assert scene.payout_sgd == 0
    assert any("Not covered on your Plus plan" in n for n in scene.verifier_notes)


def test_not_covered_on_plan_beats_a_dispute():
    cites = [("Section 22-benefit-1", "We will pay for such unauthorised transactions.")]
    adv = verdict("advocate", "covered", cites, payout=800)
    ins = verdict("insurer", "not_covered", cites, payout=0)
    scene = verify_scene(scenario(800, clause_ids=["Section 22-benefit-1"]), adv, ins, SINGLIFE_PLUS)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("not_covered", 0, 800)
    assert any("Not covered on your Plus plan" in n for n in scene.verifier_notes)


def test_not_covered_on_plan_beats_depends_on():
    cites = [("Section 22-benefit-1", "We will pay for such unauthorised transactions.")]
    adv, ins = both("covered", cites, payout=800, depends_on="whether you reported the theft to the police")
    scene = verify_scene(scenario(800, clause_ids=["Section 22-benefit-1"]), adv, ins, SINGLIFE_PLUS)
    assert scene.outcome == "not_covered"


def test_agreed_not_covered_pays_nothing():
    cites = [("7.1", "We will not pay any claim arising from a pre-existing condition.")]
    adv, ins = both("not_covered", cites, payout=0)
    scene = verify_scene(scenario(3200, clause_ids=["7.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("not_covered", 0, 3200)


# Rule 8: the code computes the money


def test_ankle_excess_only_is_covered():
    adv, ins = both("covered", MEDICAL, payout=1400)
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd, scene.excess_sgd) == ("covered", 1400, 100, 100)
    assert any("You pay $100 excess" in n for n in scene.verifier_notes)


def test_phone_per_item_limit_is_partial():
    cites = [("4.1", "up to $500 for any one item, pair or set")]
    adv, ins = both("partial", cites, payout=500)
    scene = verify_scene(scenario(1200, clause_ids=["4.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("partial", 500, 700)
    assert "Pays up to $500 for any one item." in scene.verifier_notes


def test_limit_and_excess_together_applies_excess_first():
    # D18: the excess comes off the bill first, then the cap applies to what the insurer pays
    # (Singlife p.13 excess definition, p.18 "maximum amount We will pay"): min(2,500 - 100, 2,000).
    cites = [("9.1", "We will pay outpatient treatment up to $2,000.")]
    adv, ins = both("partial", cites, payout=2000)
    scene = verify_scene(scenario(2500, clause_ids=["9.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("partial", 2000, 500)
    assert "Pays up to the policy limit of $2,000." in scene.verifier_notes


def test_shortfall_zero_is_covered_without_excess_note():
    cites = [("5.1", "We will pay your unused travel and accommodation costs that cannot be refunded")]
    adv, ins = both("covered", cites, payout=900)
    scene = verify_scene(scenario(900, clause_ids=["5.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("covered", 900, 0)
    assert not any("excess" in n for n in scene.verifier_notes)


def test_demosure_9_hour_delay_pays_one_block():
    cites = [("3.1", "we will pay $100 for every full 6 hours of delay")]
    adv, ins = both("partial", cites, payout=100)
    scene = verify_scene(scenario(150, hours=9, clause_ids=["3.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("partial", 100, 50)


def test_fwd_business_9_hour_delay_pays_three_blocks():
    cites = [("travel-delay", "for each interval of 3 or 6 continuous hours your trip is delayed")]
    adv, ins = both("partial", cites, payout=150)
    scene = verify_scene(scenario(200, hours=9, clause_ids=["travel-delay"]), adv, ins, FWD_BUSINESS)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("partial", 150, 50)


def test_time_based_allowance_is_not_capped_by_the_cost_estimate():
    # DemoSure 3.1 pays a fixed $100 per full 6 hours, whatever was spent.
    cites = [("3.1", "we will pay $100 for every full 6 hours of delay")]
    adv, ins = both("covered", cites, payout=200)
    scene = verify_scene(scenario(120, hours=13, clause_ids=["3.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd, scene.you_pay_sgd) == ("covered", 200, 0)
    assert any("paid regardless of cost" in n for n in scene.verifier_notes)


def test_time_based_allowance_takes_off_an_excess_first():
    # Synthetic: no real policy here has an excess on a delay benefit, but D18 says excess first.
    delay = DEMOSURE.clauses[1].model_copy(update={"excess_sgd": 50})
    policy = DEMOSURE.model_copy(update={"clauses": [delay]})
    cites = [("3.1", "we will pay $100 for every full 6 hours of delay")]
    adv, ins = both("partial", cites, payout=150)
    scene = verify_scene(scenario(300, hours=13, clause_ids=["3.1"]), adv, ins, policy)
    assert scene.payout_sgd == 150


def test_time_based_allowance_still_stops_at_the_cap():
    cites = [("3.1", "we will pay $100 for every full 6 hours of delay")]
    adv, ins = both("covered", cites, payout=1000)
    scene = verify_scene(scenario(2000, hours=80, clause_ids=["3.1"]), adv, ins, DEMOSURE)
    assert scene.payout_sgd == 1000
    assert "Capped at the policy limit of $1,000." in scene.verifier_notes


def test_time_based_without_hours_has_no_payout():
    cites = [("3.1", "we will pay $100 for every full 6 hours of delay")]
    adv, ins = both("partial", cites)
    scene = verify_scene(scenario(150, hours=None, clause_ids=["3.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd) == ("partial", None)
    assert any("Depends on delay length" in n for n in scene.verifier_notes)


def test_no_amount_in_policy_keeps_lawyers_label():
    cites = [("x.1", "We will pay reasonable costs to rebook your trip.")]
    adv, ins = both("covered", cites, payout=900)
    scene = verify_scene(scenario(900, clause_ids=["x.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.payout_sgd) == ("covered", None)
    assert any("Amount not stated in policy" in n for n in scene.verifier_notes)


def test_covered_without_citing_any_benefit_is_unverified():
    cites = [("7.1", "We will not pay any claim arising from a pre-existing condition.")]
    adv, ins = both("covered", cites, payout=1500)
    scene = verify_scene(scenario(1500, clause_ids=["7.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.unverified_reason) == ("unverified", "no_benefit")
    assert any("benefit" in n for n in scene.verifier_notes)


def test_payout_zero_but_lawyers_say_covered_is_unverified():
    cites = [("3.1", "we will pay $100 for every full 6 hours of delay")]
    adv, ins = both("covered", cites, payout=100)
    scene = verify_scene(scenario(80, hours=4, clause_ids=["3.1"]), adv, ins, DEMOSURE)
    assert (scene.outcome, scene.unverified_reason) == ("unverified", "zero_payout")
    assert scene.verifier_notes


# Age-dependent caps (D17)


MEDICAL_FWD = [("medical-overseas", "need to get medically necessary treatment there")]


@pytest.mark.parametrize(("age", "outcome", "payout"), [(72, "partial", 100_000), (40, "covered", 150_000)])
def test_fwd_medical_cap_is_picked_by_age(age, outcome, payout):
    adv, ins = both("covered", MEDICAL_FWD)
    scene = verify_scene(scenario(150_000, age=age, clause_ids=["medical-overseas"]), adv, ins, FWD_BUSINESS)
    assert (scene.outcome, scene.payout_sgd) == (outcome, payout)


def test_unknown_age_uses_lowest_cap_and_says_so():
    # Never overstate a payout: with no age, use the lowest age cap (FWD Business 70+, p.7: S$100,000).
    adv, ins = both("covered", MEDICAL_FWD)
    scene = verify_scene(scenario(150_000, age=None, clause_ids=["medical-overseas"]), adv, ins, FWD_BUSINESS)
    assert (scene.outcome, scene.payout_sgd) == ("partial", 100_000)
    assert any("Assumed the lowest age limit" in n for n in scene.verifier_notes)


def test_age_21_to_25_uses_adult_cap_with_student_note():
    adv, ins = both("covered", MEDICAL_FWD)
    scene = verify_scene(scenario(150_000, age=23, clause_ids=["medical-overseas"]), adv, ins, FWD_BUSINESS)
    assert scene.payout_sgd == 150_000
    assert any("may count as a child if studying full-time" in n for n in scene.verifier_notes)


# Rule 4: the LLM's own payout is only checked, never trusted


def test_lawyer_payout_far_from_computed_adds_a_note():
    adv, ins = both("covered", MEDICAL, payout=1500)
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert scene.payout_sgd == 1400
    assert any("differs" in n for n in scene.verifier_notes)


def test_excess_only_shortfall_adds_no_limit_note():
    adv, ins = both("covered", MEDICAL, payout=1400)
    scene = verify_scene(scenario(1500), adv, ins, DEMOSURE)
    assert scene.verifier_notes == ["You pay $100 excess."]
