"""Director: verified scenes -> short scene text and scene-kit choices, in one call for all scenes.

The Director never writes money; the money, outcome and clauses are copied from the Verifier's
result by code in `assemble_scene`. If the Director's answer is still invalid after the re-ask,
`salvage` keeps its valid fields and shortens over-long text (D36); if it fails outright or skips a
scene, `fallback_direction` builds a plain scene from the scenario so the trailer still plays.
"""

import json
import re

from pydantic import ValidationError
from rapidfuzz import fuzz

from app.llm import InvalidOutput, LLMClient, LLMError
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
# Text limits, matching Caption, Bubble and DoNowStep in schemas.py.
CAPTION_MAX, BUBBLE_MAX, STEP_MAX, QUESTION_MAX = 60, 50, 60, 200
MAX_PROPS, MAX_STEPS = 3, 4
DIRECTOR_FIELDS = ("background_id", "pose", "props", "caption", "do_now", "dispute")
SAME_STEP_RATIO = 85  # claim steps this similar (token set ratio) are the same step worded twice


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
    except InvalidOutput as exc:
        directed = salvage(exc.last_text, scenes, destination)
    except LLMError:
        directed = {}
    return {vs.scenario.id: directed.get(vs.scenario.id) or fallback_direction(vs, destination) for vs in scenes}


def shorten(text: str, limit: int) -> str:
    """Fit text in `limit` characters, cutting at a word boundary and ending with an ellipsis."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:.-") + "…"


def unique_steps(steps: list[str]) -> list[str]:
    """Drop steps that repeat an earlier one in other words, e.g. the two lawyers' versions of
    "Tell us about a claim within 30 days"."""
    kept: list[str] = []
    for step in (" ".join(s.split()) for s in steps):
        if step and not any(fuzz.token_set_ratio(step.lower(), k.lower()) >= SAME_STEP_RATIO for k in kept):
            kept.append(step)
    return kept


def _fit_steps(steps: list[str]) -> list[str]:
    return [shorten(s, STEP_MAX) for s in unique_steps(steps)][:MAX_STEPS]


def _fitted(item: dict) -> dict:
    """The Director fields of one scene, with lists trimmed and text shortened to the schema limits."""
    fields = {k: item[k] for k in DIRECTOR_FIELDS if k in item}
    if isinstance(fields.get("caption"), str):
        fields["caption"] = shorten(fields["caption"], CAPTION_MAX)
    if isinstance(fields.get("props"), list):
        fields["props"] = fields["props"][:MAX_PROPS]
    if isinstance(fields.get("do_now"), list):
        fields["do_now"] = _fit_steps([s for s in fields["do_now"] if isinstance(s, str)])
    dispute = fields.get("dispute")
    if isinstance(dispute, dict):
        dispute = dict(dispute)
        for key, limit in (("advocate_bubble", BUBBLE_MAX), ("insurer_bubble", BUBBLE_MAX), ("insurer_question", QUESTION_MAX)):
            if isinstance(dispute.get(key), str):
                dispute[key] = shorten(dispute[key], limit)
        fields["dispute"] = dispute
    return fields


def salvage(text: str, scenes: list[VerifiedScene], destination: str) -> dict[str, DirectorOutput]:
    """Use what is valid in a Director answer that failed validation (D36).

    Over-long text is shortened at a word boundary, and each field that is still invalid after
    that comes from `fallback_direction`, so one bad bubble doesn't cost every scene its art and
    wording. Scenes missing from the answer are left to the caller's fallback.
    """
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {}
    items = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return {}
    by_id = {vs.scenario.id: vs for vs in scenes}
    salvaged: dict[str, DirectorOutput] = {}
    for item in items:
        if not isinstance(item, dict) or item.get("scenario_id") not in by_id:
            continue
        vs = by_id[item["scenario_id"]]
        merged = fallback_direction(vs, destination).model_dump()
        for field, value in _fitted(item).items():
            trial = {**merged, field: value}
            try:
                DirectorOutput.model_validate(trial)
            except ValidationError:
                continue
            merged = trial
        salvaged[vs.scenario.id] = DirectorOutput.model_validate(merged)
    return salvaged


def scene_setting(vs: VerifiedScene, destination: str) -> str:
    """The day and place line, built in code rather than by the model."""
    day = vs.scenario.day
    place = destination or "Your trip"
    return shorten(f"Day {day} · {place}" if day else place, 60)


def fallback_direction(vs: VerifiedScene, destination: str) -> DirectorOutput:
    sc = vs.scenario
    steps = [] if vs.outcome in ("not_covered", "unverified", "incomplete") else _fit_steps(
        [step for v in (vs.advocate, vs.insurer) if v for step in v.conditions_to_claim]
    )
    dispute = None
    if vs.outcome in DEBATE_OUTCOMES and vs.advocate and vs.insurer:
        dispute = DirectorDispute(
            advocate_bubble=shorten(f"Traveller's side: {vs.advocate.outcome.replace('_', ' ')}", 50),
            insurer_bubble=shorten(f"Insurer's side: {vs.insurer.outcome.replace('_', ' ')}", 50),
            insurer_question=shorten(f"Does my policy cover this: {sc.title}?", 200),
        )
    return DirectorOutput(
        scenario_id=sc.id, background_id="city", pose="standing", props=[],
        caption=shorten(sc.title, 60),
        do_now=steps, dispute=dispute,
    )


def conflict_question(question: str, conflict_note: str) -> str:
    """The insurer question for a conflict must name both amounts; if the Director's doesn't, build one."""
    amounts = AMOUNT.findall(conflict_note)
    if amounts and all(a in question for a in amounts):
        return question
    note = re.sub(r"\s+", " ", conflict_note).strip()
    return shorten(f"My policy gives two different limits. {note} Which limit applies to my claim?", 200)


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
