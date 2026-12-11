"""Lawyers: the advocate and the insurer argue one scenario from opposite sides, with one prompt."""

from collections.abc import Awaitable, Callable
from typing import Literal

from app.agents.verifier import check_citations
from app.llm import LLMClient, LLMTimeout
from app.prompt_loader import load_prompt
from app.schemas import Citation, CitationFix, Clause, ClauseMap, Scenario, TripProfile, Verdict

Role = Literal["advocate", "insurer"]
OnRetry = Callable[[Role, list[CitationFix]], Awaitable[None]]
GENERAL_SECTIONS = ("general exception", "general exclusion", "general condition", "claim condition", "claims condition")
FAULT_SCENARIO, FAULT_ROLE = "s1", "advocate"
FAKE_CITATION = [{"clause_id": "9.9", "quote": "We will pay every claim in full, whatever happened."}]
ADD_ON_WORDS = ("add-on", "add on", "optional cover", "optional benefit", "unless otherwise stated on your policy schedule")


def policy_has_add_ons(clause_map: ClauseMap) -> bool:
    """True if the policy itself mentions optional covers that must be bought separately."""
    return any(w in f"{c.section} {c.text}".lower() for c in clause_map.clauses for w in ADD_ON_WORDS)


def trip_for_lawyers(trip: TripProfile, clause_map: ClauseMap) -> str:
    """The trip profile as lawyers see it. The add-on list is left out when the policy has no add-ons,
    so an empty list can't prompt an argument about an add-on the policy never mentions (D20)."""
    exclude = None if policy_has_add_ons(clause_map) else {"add_ons"}
    return trip.model_dump_json(indent=1, exclude=exclude)


def clauses_for(scenario: Scenario, clause_map: ClauseMap) -> list[Clause]:
    """The scenario's clauses plus every definition, general exclusion or condition and claim condition, in policy order."""
    wanted = set(scenario.clause_ids)
    return [
        c for c in clause_map.clauses
        if c.id in wanted or c.type == "definition" or any(g in c.section.lower() for g in GENERAL_SECTIONS)
    ]


def format_clause(c: Clause) -> str:
    facts = [c.type]
    if c.amount_sgd is not None:
        facts.append(f"amount {c.amount_sgd:g}")
    if c.per_hours:
        facts.append(f"per {c.per_hours} hours")
    if c.max_sgd is not None:
        facts.append(f"max {c.max_sgd:g}")
    if c.excess_sgd is not None:
        facts.append(f"excess {c.excess_sgd:g}")
    if c.not_covered_on_plan:
        facts.append("NOT COVERED on the chosen plan")
    if c.age_limits:
        facts.append(f"limits by age: {c.age_limits.model_dump_json()}")
    if c.limits_note:
        facts.append(f"limits note: {c.limits_note}")
    if c.conflict_note:
        facts.append(f"conflict note: {c.conflict_note}")
    return f"{c.id} ({', '.join(facts)}): \"{c.text}\""


def _user_prompt(scenario: Scenario, trip: TripProfile, clause_map: ClauseMap, clauses: list[Clause]) -> str:
    return (
        f"Chosen plan: {clause_map.plan or 'the only plan in this policy'}\n\n"
        f"Trip profile:\n{trip_for_lawyers(trip, clause_map)}\n\n"
        f"Scenario:\n{scenario.model_dump_json(indent=1)}\n\n"
        "Clauses you may cite:\n" + "\n".join(format_clause(c) for c in clauses)
    )


def _retry_prompt(user: str, problems: list[CitationFix]) -> str:
    return (
        f"{user}\n\n"
        "The checker rejected your previous answer's citations:\n"
        + "\n".join(f"- {p}" for p in problems)
        + "\nCite only clause ids from the list above, and copy every quote word for word from that clause."
    )


async def argue(
    client: LLMClient,
    role: Role,
    scenario: Scenario,
    trip: TripProfile,
    clause_map: ClauseMap,
    on_retry: OnRetry | None = None,
) -> Verdict:
    """One lawyer's answer. If the Verifier rejects its citations, it is re-asked once with the notes.

    The second answer is returned even if it is still invalid; the Verifier then marks the scene
    "couldn't verify".
    """
    system = load_prompt("lawyer").replace("{role}", role)
    user = _user_prompt(scenario, trip, clause_map, clauses_for(scenario, clause_map))
    tier = client.settings.lawyer_tier
    fault = client.settings.force_fault if (scenario.id, role) == (FAULT_SCENARIO, FAULT_ROLE) else ""

    if fault == "timeout":
        raise LLMTimeout("injected fault: the advocate timed out (FORCE_FAULT=timeout)")
    verdict = (await client.call_json(role, tier, system, user, Verdict)).model_copy(update={"role": role})
    if fault in ("bad_citation", "bad_citation_twice"):
        verdict = _inject_fake_citation(verdict)
    problems = check_citations(verdict, clause_map)
    if not problems:
        return verdict
    if on_retry is not None:
        await on_retry(role, problems)
    retry = await client.call_json(role, tier, system, _retry_prompt(user, problems), Verdict)
    retry = retry.model_copy(update={"role": role})
    return _inject_fake_citation(retry) if fault == "bad_citation_twice" else retry


def _inject_fake_citation(verdict: Verdict) -> Verdict:
    """Demo fault (FORCE_FAULT): replace the citations with one to a clause that doesn't exist.
    Everything after this, the Verifier catching it and the re-ask, is the real pipeline."""
    return verdict.model_copy(update={"citations": [Citation(**c) for c in FAKE_CITATION]})
