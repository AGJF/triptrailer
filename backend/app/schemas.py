"""Typed contracts passed between the agents and to the frontend."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Caption = Annotated[str, Field(min_length=1, max_length=60)]
Bubble = Annotated[str, Field(min_length=1, max_length=50)]
DoNowStep = Annotated[str, Field(min_length=1, max_length=60)]
Money = Annotated[float, Field(ge=0)]
UnverifiedReason = Literal["citation", "zero_payout", "no_benefit"]

ClauseType = Literal["benefit", "exclusion", "condition", "limit", "definition"]
LawyerOutcome = Literal["covered", "partial", "not_covered"]
SceneOutcome = Literal[
    "covered",
    "partial",
    "not_covered",
    "depends",
    "disputed",
    "vague",
    "unverified",
    "incomplete",
]
CitationCheck = Literal["valid", "invalid"]


# Reader


class AgeLimits(BaseModel):
    """Caps that differ by the traveller's age group, for the chosen plan."""

    adult_under_70: Money | None = None
    adult_70_plus: Money | None = None
    child: Money | None = None


class Clause(BaseModel):
    id: str = Field(min_length=1, description='Clause number as printed, e.g. "4.2(b)"')
    section: str = Field(description='Section heading, e.g. "Travel Delay"')
    page: int = Field(ge=1)
    type: ClauseType
    amount_sgd: Money | None = Field(default=None, description="Benefit limit in SGD, if any")
    amount_unit: str | None = Field(default=None, description='e.g. "per 6 hours", "per trip"')
    per_hours: int | None = Field(
        default=None,
        ge=1,
        description="For time-based benefits: amount_sgd is paid per this many full hours",
    )
    max_sgd: Money | None = Field(default=None, description="Cap on the total paid under this clause")
    excess_sgd: Money | None = Field(default=None, description="Amount the policyholder pays first")
    not_covered_on_plan: bool = Field(
        default=False, description='True if the policy says "Not Covered" for this benefit under the chosen plan'
    )
    conflict_note: str | None = Field(
        default=None, description="Set when the policy states two different numbers for the same limit"
    )
    limits_note: str | None = Field(
        default=None, description="Set when per-item limits differ by item type, so no single per-item amount applies"
    )
    age_limits: AgeLimits | None = Field(
        default=None, description="Caps by age group; max_sgd holds the adult-under-70 figure"
    )
    text: str = Field(min_length=1, description="Clause text copied from the policy")


class PolicyPlans(BaseModel):
    """Plan names found in the policy's benefit tables, lowest cover first."""

    is_travel_policy: bool
    plans: list[str] = Field(default_factory=list, description='e.g. ["Lite", "Plus", "Prestige"]')
    table_pages: list[int] = Field(
        default_factory=list, description="Pages holding the benefit or summary table with per-plan amounts"
    )


class ClauseText(BaseModel):
    """One clause from the Reader's first (text) pass: words only, no numbers."""

    id: str = Field(min_length=1)
    section: str
    page: int = Field(ge=1)
    type: ClauseType
    text: str = Field(min_length=1)


class ClauseTextMap(BaseModel):
    policy_name: str | None = None
    clauses: list[ClauseText]


class ClauseTextFix(BaseModel):
    id: str
    text: str = Field(min_length=1)


class ClauseTextFixes(BaseModel):
    clauses: list[ClauseTextFix]


class ClauseNumbers(BaseModel):
    """The numbers for one clause, filled in by the Reader's second (numbers) pass."""

    id: str
    amount_sgd: Money | None = None
    per_hours: int | None = Field(default=None, ge=1)
    max_sgd: Money | None = None
    excess_sgd: Money | None = None
    not_covered_on_plan: bool = False
    conflict_note: str | None = Field(
        default=None,
        description='Both conflicting numbers and where each is printed, e.g. "Summary table: S$600 per article (Plus). Clause text: S$700 for any article."',
    )
    limits_note: str | None = Field(
        default=None,
        description='Per-item limits that differ by item type, e.g. "Per-item limits vary by item type: laptop/tablet S$1,000 total, phone S$500 total, jewellery S$500 total, other items S$500 each."',
    )
    age_limits: AgeLimits | None = None


class ClauseNumbersList(BaseModel):
    clauses: list[ClauseNumbers]


class ClauseMap(BaseModel):
    is_travel_policy: bool
    policy_name: str | None = None
    plan: str | None = Field(default=None, description="Plan whose amounts were extracted")
    plan_assumed: bool = Field(default=False, description="True if the user chose 'Not sure'")
    clauses: list[Clause]
    dropped_clause_ids: list[str] = Field(
        default_factory=list, description="Clauses removed because their text was not found in the policy"
    )
    numbers_fallback: bool = Field(
        default=False, description="True if the backup (fast) model read the numbers because the smart one was overloaded"
    )

    @model_validator(mode="after")
    def ids_are_unique(self) -> "ClauseMap":
        seen: set[str] = set()
        duplicates = {c.id for c in self.clauses if c.id in seen or seen.add(c.id)}
        if duplicates:
            raise ValueError(f"clause ids must be unique; repeated: {sorted(duplicates)}")
        return self

    def get(self, clause_id: str) -> Clause | None:
        return next((c for c in self.clauses if c.id == clause_id), None)


# Trip parser


class Traveller(BaseModel):
    relation: str = Field(default="traveller", description='"self", "mother", "spouse", "child", ...')
    age: int | None = Field(default=None, ge=0, le=120, description="null when the traveller did not say")
    conditions: list[str] = Field(default_factory=list, description="Health conditions the traveller stated")


class TripProfile(BaseModel):
    destination: str = Field(min_length=1)
    duration_days: int | None = Field(default=None, ge=1, le=365)
    travellers: list[Traveller] = Field(min_length=1)
    activities: list[str] = Field(default_factory=list)
    add_ons: list[str] = Field(
        default_factory=list,
        description='Optional covers the user says they bought, e.g. ["winter sports"]',
    )
    notes: str = ""


# Scriptwriter


class Scenario(BaseModel):
    id: str = Field(min_length=1)
    day: int | None = Field(default=None, ge=1)
    title: str = Field(min_length=1, max_length=60)
    event: str = Field(min_length=1, description="One-sentence story beat")
    why_likely: str
    estimated_cost_sgd: Money
    traveller_age: int | None = Field(
        default=None,
        ge=0,
        le=120,
        description="Age of the traveller this scenario happens to, from the trip profile; null for whole-group events",
    )
    duration_hours: float | None = Field(
        default=None,
        ge=0,
        description="Hours a time-based benefit counts: a delay, a hospital stay, a quarantine",
    )
    clause_ids: list[str] = Field(min_length=1)


MAX_SCENARIOS = 6


class ScenarioList(BaseModel):
    scenarios: list[Scenario] = Field(
        min_length=4,
        description="Most likely first; anything after the first 6 is dropped",
    )

    @field_validator("scenarios")
    @classmethod
    def keep_most_likely(cls, scenarios: list[Scenario]) -> list[Scenario]:
        return scenarios[:MAX_SCENARIOS]


# Lawyers


class Citation(BaseModel):
    clause_id: str = Field(min_length=1)
    quote: str = Field(min_length=1, description="Copied word for word from the clause text")


class Verdict(BaseModel):
    role: Literal["advocate", "insurer"]
    outcome: LawyerOutcome
    claimed_payout_sgd: Money | None = None
    citations: list[Citation] = Field(min_length=1)
    reasoning: str = Field(min_length=1, max_length=600)
    conditions_to_claim: list[str] = Field(default_factory=list)
    depends_on: str | None = Field(
        default=None,
        max_length=150,
        description='Trip detail the answer hinges on, e.g. "were you on a marked trail?"',
    )
    wording_unclear: bool = Field(
        default=False,
        description="True if the clause wording itself is vague, even though a side was picked",
    )


# Verifier (code, no LLM)


class CitationFix(BaseModel):
    """One citation problem the Verifier caught and sent back to a lawyer."""

    role: Literal["advocate", "insurer"]
    clause_id: str
    problem: Literal["no_such_clause", "quote_not_found"]

    @property
    def message(self) -> str:
        if self.problem == "no_such_clause":
            return f"{self.role}: clause {self.clause_id} does not exist in this policy"
        return f"{self.role}: quote not found in clause {self.clause_id}"


LEGACY_FIX = re.compile(r"(advocate|insurer): (?:clause (\S+) does not exist|quote not found in clause (\S+))")


def _upgrade_fixes(fixes: list) -> list:
    """Runs recorded before CitationFix stored each problem as its message; rebuild those."""
    upgraded = []
    for fix in fixes:
        if isinstance(fix, str):
            match = LEGACY_FIX.search(fix)
            if match is None:
                continue
            role, missing, misquoted = match.groups()
            fix = {"role": role, "clause_id": missing or misquoted,
                   "problem": "no_such_clause" if missing else "quote_not_found"}
        upgraded.append(fix)
    return upgraded


class IfYes(BaseModel):
    """What a Depends scene becomes if the traveller's answer is yes, worked out by the Verifier (D31)."""

    outcome: LawyerOutcome
    payout_sgd: Money | None = None
    you_pay_sgd: Money | None = None


class VerifiedScene(BaseModel):
    scenario: Scenario
    outcome: SceneOutcome
    label: str | None = Field(
        default=None, description='Scene title when it differs from the outcome name, e.g. "Policy gives two different limits"'
    )
    payout_sgd: Money | None = None
    you_pay_sgd: Money | None = None
    excess_sgd: Money | None = None
    advocate: Verdict | None = None
    insurer: Verdict | None = None
    verifier_notes: list[str] = Field(default_factory=list)
    unverified_reason: UnverifiedReason | None = None
    citation_fixes: list[CitationFix] = Field(
        default_factory=list, description="Citation problems the Verifier caught and sent back to a lawyer"
    )
    if_yes: IfYes | None = None


# Director (LLM writes only words and kit ids)


class DirectorDispute(BaseModel):
    advocate_bubble: Bubble
    insurer_bubble: Bubble
    insurer_question: str = Field(min_length=1, max_length=200)


class DirectorOutput(BaseModel):
    scenario_id: str
    background_id: str = Field(description="Scene kit background id; unknown ids fall back")
    pose: str = Field(description="Traveller pose id; unknown ids fall back")
    props: list[str] = Field(default_factory=list, max_length=3)
    caption: Caption
    do_now: list[DoNowStep] = Field(default_factory=list, max_length=4)
    dispute: DirectorDispute | None = None


class DirectorScenes(BaseModel):
    scenes: list[DirectorOutput]


# Frontend scene (assembled in code from VerifiedScene + DirectorOutput)


class MoneyMeter(BaseModel):
    estimated_cost_sgd: Money
    insurer_pays_sgd: Money | None
    you_pay_sgd: Money | None
    excess_sgd: Money | None = None


class Dispute(DirectorDispute):
    advocate: Verdict
    insurer: Verdict


class ClauseRef(BaseModel):
    """A cited clause as the "Read more" drawer shows it: full text and PDF page."""

    id: str
    section: str
    page: int
    text: str
    quote: str
    type: ClauseType | None = None


class Scene(BaseModel):
    scenario_id: str
    day: int | None = None
    outcome: SceneOutcome
    label: str | None = None
    background_id: str
    pose: str
    props: list[str]
    setting: Caption
    caption: Caption
    money: MoneyMeter
    clauses: list[ClauseRef]
    do_now: list[DoNowStep]
    depends_on: str | None = None
    notes: list[str] = Field(default_factory=list)
    dispute: Dispute | None = None
    unverified_reason: UnverifiedReason | None = None
    citation_fixes: list[CitationFix] = Field(default_factory=list)
    if_yes: IfYes | None = None

    @field_validator("citation_fixes", mode="before")
    @classmethod
    def _legacy_fixes(cls, value):
        return _upgrade_fixes(value) if isinstance(value, list) else value


class RunResult(BaseModel):
    policy_name: str | None
    plan: str | None
    plan_assumed: bool = False
    trip: TripProfile
    scenes: list[Scene]
    labels: "RunLabels"
    fallbacks: list[str] = Field(default_factory=list, description="Agents that used the backup model (D22)")
    trace_by_role: dict[str, dict] = Field(default_factory=dict)
    trace_totals: dict = Field(default_factory=dict)
    cached: list[str] = Field(default_factory=list, description="Roles whose output came from the cache, so they made no call")
    pdf_sha256: str | None = Field(None, description="SHA-256 of the policy PDF, so the player links PDF pages only to the same file (D32)")


class RunLabels(BaseModel):
    mode: Literal["live", "replay"]
    source: Literal["real", "seeded"]
    injected: bool = False


RunResult.model_rebuild()
