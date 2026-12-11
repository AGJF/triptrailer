"""Director: verified scenes -> short scene text and scene-kit choices, in one call for all scenes.

The Director never writes money; the money, outcome and clauses are copied from the Verifier's
result by code in `assemble_scene`. If the Director fails or skips a scene, `fallback_direction`
builds a plain scene from the scenario so the trailer still plays.
"""

import json
import re

from app.llm import LLMClient, LLMError
from app.prompt_loader import load_prompt
from app.text import AMOUNT
from app.schemas import (
    ClauseMap,
    ClauseRef,
    DirectorDispute,
    DirectorOutput,
    DirectorScenes,
    Dispute,
    MoneyMeter,
    Scene,
    VerifiedScene,
)

SCENE_KIT = {
    "backgrounds": ["city", "indoor", "airport", "hospital", "ski_slope", "beach", "hotel"],
    "poses": ["standing", "hurt", "worried", "happy"],
    "props": ["suitcase", "plane", "phone", "camera", "receipt", "passport", "snowboard", "car", "scale", "magnifier"],
}
DEBATE_OUTCOMES = ("disputed", "vague")


def _brief(vs: VerifiedScene) -> dict:
    sc = vs.scenario
    lawyers = {
        v.role: {"outcome": v.outcome, "reasoning": v.reasoning, "conditions_to_claim": v.conditions_to_claim,
                 "depends_on": v.depends_on}
        for v in (vs.advocate, vs.insurer) if v is not None
    }
    return {
        "scenario_id": sc.id, "outcome": vs.outcome, "label": vs.label, "day": sc.day,
        "title": sc.title, "event": sc.event, "lawyers": lawyers, "notes": vs.verifier_notes,
    }


async def direct(client: LLMClient, scenes: list[VerifiedScene], destination: str) -> dict[str, DirectorOutput]:
    user = (
        f"Scene kit:\n{json.dumps(SCENE_KIT)}\n\nTrip destination: {destination}\n\n"
        f"Verified scenes:\n{json.dumps([_brief(s) for s in scenes], ensure_ascii=False, indent=1)}"
    )
    result = await client.call_json("director", "fast", load_prompt("director"), user, DirectorScenes)
    return {d.scenario_id: d for d in result.scenes}


async def direct_or_fallback(client: LLMClient, scenes: list[VerifiedScene], destination: str) -> dict[str, DirectorOutput]:
    try:
        directed = await direct(client, scenes, destination)
    except LLMError:
        directed = {}
    return {vs.scenario.id: directed.get(vs.scenario.id) or fallback_direction(vs, destination) for vs in scenes}


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def scene_setting(vs: VerifiedScene, destination: str) -> str:
    """The day and place line, built in code rather than by the model."""
    day = vs.scenario.day
    place = destination or "Your trip"
    return _short(f"Day {day} · {place}" if day else place, 60)


def fallback_direction(vs: VerifiedScene, destination: str) -> DirectorOutput:
    sc = vs.scenario
    steps = [] if vs.outcome in ("not_covered", "unverified", "incomplete") else [
        _short(step, 60) for v in (vs.advocate, vs.insurer) if v for step in v.conditions_to_claim
    ]
    dispute = None
    if vs.outcome in DEBATE_OUTCOMES and vs.advocate and vs.insurer:
        dispute = DirectorDispute(
            advocate_bubble=_short(f"Traveller's side: {vs.advocate.outcome.replace('_', ' ')}", 50),
            insurer_bubble=_short(f"Insurer's side: {vs.insurer.outcome.replace('_', ' ')}", 50),
            insurer_question=_short(f"Does my policy cover this: {sc.title}?", 200),
        )
    return DirectorOutput(
        scenario_id=sc.id, background_id="city", pose="standing", props=[],
        caption=_short(sc.title, 60),
        do_now=list(dict.fromkeys(steps))[:4], dispute=dispute,
    )


def conflict_question(question: str, conflict_note: str) -> str:
    """The insurer question for a conflict must name both amounts; if the Director's doesn't, build one."""
    amounts = AMOUNT.findall(conflict_note)
    if amounts and all(a in question for a in amounts):
        return question
    note = re.sub(r"\s+", " ", conflict_note).strip()
    return _short(f"My policy gives two different limits. {note} Which limit applies to my claim?", 200)


def assemble_scene(vs: VerifiedScene, d: DirectorOutput, clause_map: ClauseMap, destination: str) -> Scene:
    """Combine the Verifier's facts (outcome, money, clauses) with the Director's words."""
    refs: dict[str, ClauseRef] = {}
    for verdict in (vs.advocate, vs.insurer):
        for citation in verdict.citations if verdict else []:
            clause = clause_map.get(citation.clause_id)
            if clause and clause.id not in refs:
                refs[clause.id] = ClauseRef(id=clause.id, section=clause.section, page=clause.page,
                                            text=clause.text, quote=citation.quote, type=clause.type)
    dispute = None
    if vs.outcome in DEBATE_OUTCOMES and d.dispute and vs.advocate and vs.insurer:
        dispute = Dispute(**d.dispute.model_dump(), advocate=vs.advocate, insurer=vs.insurer)
        conflict = next((c.conflict_note for c in map(clause_map.get, refs) if c and c.conflict_note), None)
        if vs.outcome == "vague" and conflict:
            dispute.insurer_question = conflict_question(dispute.insurer_question, conflict)
    depends_on = next((v.depends_on for v in (vs.advocate, vs.insurer) if v and v.depends_on), None)
    notes = list(vs.verifier_notes)
    if clause_map.numbers_fallback:
        notes.append("Amounts read by the backup model: check them against your policy.")
    if clause_map.plan_assumed and clause_map.plan:
        notes.append(f"Assumed {clause_map.plan} plan. Check your policy schedule.")
    return Scene(
        scenario_id=vs.scenario.id, day=vs.scenario.day, outcome=vs.outcome, label=vs.label,
        background_id=d.background_id, pose=d.pose, props=d.props,
        setting=scene_setting(vs, destination), caption=d.caption,
        money=MoneyMeter(estimated_cost_sgd=vs.scenario.estimated_cost_sgd, insurer_pays_sgd=vs.payout_sgd,
                         you_pay_sgd=vs.you_pay_sgd, excess_sgd=vs.excess_sgd),
        clauses=list(refs.values()),
        do_now=[] if vs.outcome in ("not_covered", "unverified", "incomplete") else d.do_now,
        depends_on=depends_on if vs.outcome == "depends" else None,
        notes=notes, dispute=dispute,
        unverified_reason=vs.unverified_reason, citation_fixes=vs.citation_fixes, if_yes=vs.if_yes,
    )
