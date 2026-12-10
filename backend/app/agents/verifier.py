"""Verifier: pure code, no LLM. Checks the lawyers' citations, decides the scene outcome and computes the money.

Rule order (first match wins) is documented in CLAUDE.md under "Verifier rules".
"""

import math

from rapidfuzz import fuzz

from app.schemas import CitationFix, Clause, ClauseMap, Scenario, Verdict, VerifiedScene
from app.text import normalise_for_match

QUOTE_MIN_RATIO = 90
PAYOUT_TOLERANCE = 0.05
BENEFIT_TYPES = ("benefit",)


def check_citations(verdict: Verdict, clause_map: ClauseMap) -> list[CitationFix]:
    """Problems with a lawyer's citations; an empty list means every citation is valid."""
    problems: list[CitationFix] = []
    for citation in verdict.citations:
        clause = clause_map.get(citation.clause_id)
        if clause is None:
            problems.append(CitationFix(role=verdict.role, clause_id=citation.clause_id, problem="no_such_clause"))
            continue
        quote = normalise_for_match(citation.quote)
        text = normalise_for_match(clause.text)
        if quote not in text and fuzz.partial_ratio(quote, text) < QUOTE_MIN_RATIO:
            problems.append(CitationFix(role=verdict.role, clause_id=citation.clause_id, problem="quote_not_found"))
    return problems


def _cited(verdict: Verdict, clause_map: ClauseMap) -> list[Clause]:
    found = (clause_map.get(c.clause_id) for c in verdict.citations)
    return [c for c in found if c is not None]


def _primary_benefit(advocate: Verdict, insurer: Verdict, clause_map: ClauseMap) -> Clause | None:
    """The benefit clause whose numbers count: the first one both lawyers cite, else the advocate's first."""
    adv = [c for c in _cited(advocate, clause_map) if c.type in BENEFIT_TYPES]
    ins_ids = {c.id for c in _cited(insurer, clause_map) if c.type in BENEFIT_TYPES}
    shared = [c for c in adv if c.id in ins_ids]
    if shared:
        return shared[0]
    if adv:
        return adv[0]
    ins = [c for c in _cited(insurer, clause_map) if c.type in BENEFIT_TYPES]
    return ins[0] if ins else None


def _cap(clause: Clause, age: int | None, notes: list[str]) -> float | None:
    """The overall cap, picked by age group when the clause has age-dependent limits (D17)."""
    limits = clause.age_limits
    if limits is None:
        return clause.max_sgd
    if age is None:
        known = [v for v in (limits.adult_under_70, limits.adult_70_plus, limits.child) if v is not None]
        notes.append("Assumed the lowest age limit, because the traveller's age is not known.")
        return min(known) if known else clause.max_sgd
    if age < 21:
        return limits.child if limits.child is not None else clause.max_sgd
    if age >= 70:
        return limits.adult_70_plus if limits.adult_70_plus is not None else clause.max_sgd
    if age <= 25:
        notes.append("Uses the adult limit; may count as a child if studying full-time.")
    return limits.adult_under_70 if limits.adult_under_70 is not None else clause.max_sgd


def compute_payout(clause: Clause, scenario: Scenario, notes: list[str]) -> float | None:
    """What the insurer pays, or None when the policy's numbers can't give an honest figure.

    The excess comes off first, then the caps apply to what the insurer pays (D18).
    Time-based benefits are fixed cash allowances, so the cost estimate does not cap them; an
    excess, if the clause has one, still comes off first (D24).
    """
    cost = scenario.estimated_cost_sgd
    excess = clause.excess_sgd or 0
    cap = _cap(clause, scenario.traveller_age, notes)

    if clause.per_hours:
        if scenario.duration_hours is None or clause.amount_sgd is None:
            notes.append("Depends on delay length.")
            return None
        blocks = math.floor(scenario.duration_hours / clause.per_hours)
        notes.append(f"Fixed allowance: {blocks} × ${clause.amount_sgd:,.0f} (per full {clause.per_hours:g} hours), "
                     "paid regardless of cost.")
        base = blocks * clause.amount_sgd - excess
        limits = [] if cap is None else [(cap, f"Capped at the policy limit of ${cap:,.0f}.")]
    else:
        if clause.amount_sgd is None and cap is None:
            notes.append("Amount not stated in policy.")
            return None
        base = cost - excess
        limits = []
        if clause.amount_sgd is not None:
            limits.append((clause.amount_sgd, f"Pays up to ${clause.amount_sgd:,.0f} for any one item."))
        if cap is not None:
            limits.append((cap, f"Pays up to the policy limit of ${cap:,.0f}."))

    payout = base
    binding = None
    for value, reason in limits:
        if value < payout:
            payout, binding = value, reason
    if binding:
        notes.append(binding)
    return max(0.0, payout)


def _scene(scenario: Scenario, advocate, insurer, outcome: str, notes: list[str], **money) -> VerifiedScene:
    return VerifiedScene(scenario=scenario, outcome=outcome, advocate=advocate, insurer=insurer,
                         verifier_notes=notes, **money)


def verify_scene(
    scenario: Scenario, advocate: Verdict | None, insurer: Verdict | None, clause_map: ClauseMap
) -> VerifiedScene:
    """Decide one scene from the lawyers' final answers (after any re-ask). First matching rule wins."""
    notes: list[str] = []

    # 1. A lawyer never answered (timeout or rate limit).
    if advocate is None or insurer is None:
        notes.append("A lawyer agent could not finish.")
        return _scene(scenario, advocate, insurer, "incomplete", notes)

    # 2. A citation is still invalid after the re-ask.
    problems = check_citations(advocate, clause_map) + check_citations(insurer, clause_map)
    if problems:
        return _scene(scenario, advocate, insurer, "unverified", [p.message for p in problems],
                      unverified_reason="citation")

    cited = _cited(advocate, clause_map) + _cited(insurer, clause_map)
    cost = scenario.estimated_cost_sgd
    benefit = _primary_benefit(advocate, insurer, clause_map)

    # 3. The benefit is "Not Covered" on the chosen plan: a fact from the policy table, so it
    # beats any argument, dispute or condition.
    if benefit is not None and benefit.not_covered_on_plan:
        notes.append(f"Not covered on your {clause_map.plan or 'chosen'} plan (clause {benefit.id}).")
        return _scene(scenario, advocate, insurer, "not_covered", notes, payout_sgd=0, you_pay_sgd=cost)

    # 4. Vague: the policy's words or numbers can't settle it.
    conflict = next((c for c in cited if c.conflict_note), None)
    if conflict is not None:
        notes.append(f"Clause {conflict.id}: {conflict.conflict_note}")
        return _scene(scenario, advocate, insurer, "vague", notes, label="Policy gives two different limits")
    if advocate.wording_unclear and insurer.wording_unclear:
        return _scene(scenario, advocate, insurer, "vague", notes, label="Vague policy")

    # 5. The lawyers disagree on whether the policy pays (D19). Covered vs partial is a money
    # question, which the code settles below, so it is not a dispute.
    pays = {advocate.outcome != "not_covered", insurer.outcome != "not_covered"}
    if len(pays) > 1:
        return _scene(scenario, advocate, insurer, "disputed", notes)

    # 6. They agree, but the answer hinges on a fact the traveller knows.
    if advocate.depends_on or insurer.depends_on:
        return _scene(scenario, advocate, insurer, "depends", notes)

    # If they split covered/partial and no payout can be computed, keep the cautious label.
    agreed = advocate.outcome if advocate.outcome == insurer.outcome else "partial"

    # 7. Per-item limits that vary by item type: keep the label, compute nothing.
    varying = next((c for c in cited if c.limits_note), None)
    if varying is not None:
        notes.append(f"Limit depends on item type, see clause {varying.id}: {varying.limits_note}")
        return _scene(scenario, advocate, insurer, agreed, notes)

    # 8. Both say not covered.
    if agreed == "not_covered":
        return _scene(scenario, advocate, insurer, "not_covered", notes, payout_sgd=0, you_pay_sgd=cost)

    # 9. Both say covered or partial: the code computes the money and the label.
    if benefit is None:
        notes.append("Both lawyers say it is paid, but neither cites a benefit clause.")
        return _scene(scenario, advocate, insurer, "unverified", notes, unverified_reason="no_benefit")

    payout = compute_payout(benefit, scenario, notes)
    if payout is None:
        return _scene(scenario, advocate, insurer, agreed, notes)

    excess = benefit.excess_sgd or 0
    money = {"payout_sgd": payout, "you_pay_sgd": max(0.0, cost - payout), "excess_sgd": benefit.excess_sgd}
    if payout == 0:
        notes.append("The lawyers say it is paid, but the policy's numbers give $0.")
        return _scene(scenario, advocate, insurer, "unverified", notes, unverified_reason="zero_payout", **money)

    for lawyer in (advocate, insurer):
        claimed = lawyer.claimed_payout_sgd
        if claimed is not None and abs(claimed - payout) > PAYOUT_TOLERANCE * payout:
            notes.append(f"The {lawyer.role}'s estimate (${claimed:,.0f}) differs from the policy's numbers (${payout:,.0f}).")

    shortfall = cost - payout
    if shortfall <= 0:
        outcome = "covered"
    elif excess and shortfall <= excess:
        outcome = "covered"
        notes.append(f"You pay ${excess:,.0f} excess.")
    else:
        outcome = "partial"
    return _scene(scenario, advocate, insurer, outcome, notes, **money)
