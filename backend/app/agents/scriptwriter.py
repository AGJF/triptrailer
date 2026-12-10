"""Scriptwriter: trip profile + clause summary -> 4 to 6 scenarios, most likely first."""

from app.llm import LLMClient
from app.prompt_loader import load_prompt
from app.schemas import Clause, ClauseMap, Scenario, ScenarioList, TripProfile

EXCERPT_CHARS = 120


def _numbers(c: Clause) -> str:
    parts = [
        f"amount {c.amount_sgd:g}" if c.amount_sgd is not None else "",
        f"per_hours {c.per_hours}" if c.per_hours else "",
        f"max {c.max_sgd:g}" if c.max_sgd is not None else "",
        f"excess {c.excess_sgd:g}" if c.excess_sgd is not None else "",
        "NOT COVERED ON THIS PLAN" if c.not_covered_on_plan else "",
        "limits vary by item type" if c.limits_note else "",
        "limits vary by age" if c.age_limits else "",
    ]
    return ", ".join(p for p in parts if p)


def clause_summary(clause_map: ClauseMap) -> str:
    """One line per clause: id | section | type | numbers | excerpt."""
    lines = []
    for c in clause_map.clauses:
        excerpt = c.text[:EXCERPT_CHARS].replace("\n", " ")
        lines.append(f"{c.id} | {c.section} | {c.type} | {_numbers(c)} | \"{excerpt}\"")
    return "\n".join(lines)


async def write_scenarios(client: LLMClient, trip: TripProfile, clause_map: ClauseMap) -> list[Scenario]:
    """Scenarios with only clause ids that exist; a scenario left with none is dropped."""
    user = (
        f"Chosen plan: {clause_map.plan or 'the only plan in this policy'}\n\n"
        f"Trip profile:\n{trip.model_dump_json(indent=1)}\n\n"
        f"Clause summary:\n{clause_summary(clause_map)}"
    )
    result = await client.call_json("scriptwriter", "fast", load_prompt("scriptwriter"), user, ScenarioList)
    known = {c.id for c in clause_map.clauses}
    scenarios = []
    for scenario in result.scenarios:
        ids = [i for i in scenario.clause_ids if i in known]
        if ids:
            scenarios.append(scenario.model_copy(update={"clause_ids": ids}))
    return scenarios
