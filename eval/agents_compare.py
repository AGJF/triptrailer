"""Single agent vs multi-agent on the labelled DemoSure cases (npm run eval).

Usage (from backend/, venv active):
    python ../eval/agents_compare.py --runs 3

Systems:
- single: one smart call per case, given every clause of the policy and the scenario, returning a
  scene (outcome, payout, citations). Prompt: eval/single_agent.md. Nothing checks it.
- multi-smart / multi-fast: the app's debate step on the same scenario: advocate and insurer in
  parallel (smart or fast model), the citation re-ask, then the code Verifier.

Both sides get the same cached Reader clause map and the same fixed scenario, so the Reader,
Trip parser, Scriptwriter and Director are left out of the comparison (and of its cost).

Scoring, decided before running and printed in the results:
- Correct: the outcome equals expected_outcome in eval/ground_truth.yaml.
- Invalid citations: the app's own citation check (clause exists, quote matches) on every answer.
  For the single agent it counts answers the user would see with a bad citation. For the
  pipeline it counts first answers the Verifier caught and sent back, and scenes still invalid
  after the re-ask (shown as "Couldn't verify", never as an answer).
- Payout, only on cases with expected_payout_sgd: right (within $1), wrong (a different number
  shown) or none (no number shown).
- Tokens, est. cost at paid-tier prices and wall-clock seconds per case.
A second metric, next to the strict score and not replacing it: on the arguable cases (labelled
disputed or vague), how often the scene tells the user it is arguable, i.e. disputed or vague,
both of which end with a question for the insurer. A depends answer does not count.
The fault-injection cases are skipped.

Raw answers go to runs/agents-eval-<id>/ (gitignored); results go to eval/agents_results.json and
eval/agents_results.md.
"""

import argparse
import asyncio
import dataclasses
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import yaml
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from app.agents.lawyers import format_clause, trip_for_lawyers  # noqa: E402
from app.agents.reader import read_policy  # noqa: E402
from app.agents.verifier import check_citations  # noqa: E402
from app.llm import LLMClient, LLMError, make_provider  # noqa: E402
from app.schemas import Citation, Money, Scenario, Traveller, TripProfile  # noqa: E402
from app.settings import Settings  # noqa: E402
from lawyer_compare import CASES as HONESTY_CASES, debate  # noqa: E402

DEMOSURE = ROOT / "data" / "demo_policy" / "demosure.pdf"
GROUND_TRUTH = ROOT / "eval" / "ground_truth.yaml"
SINGLE_PROMPT = ROOT / "eval" / "single_agent.md"
RESULTS_JSON = ROOT / "eval" / "agents_results.json"
RESULTS_MD = ROOT / "eval" / "agents_results.md"
RUNS_DIR = ROOT / "runs"

SYSTEMS = ("single", "multi-smart", "multi-fast")
ARGUABLE = ("disputed", "vague")
PAYOUT_TOLERANCE_SGD = 1

SOLO = TripProfile(destination="Niseko, Japan", duration_days=7, travellers=[Traveller(relation="self", age=35)],
                   activities=["skiing", "hiking"])


def case(ground_truth: str, title: str, event: str, cost: float, clause_ids: list[str], trip: TripProfile = SOLO,
         **extra) -> dict:
    scenario = dict(title=title, event=event, why_likely="A common problem on this kind of trip.",
                    estimated_cost_sgd=cost, traveller_age=35, clause_ids=clause_ids, **extra)
    return {"ground_truth": ground_truth, "scenario": scenario, "trip": trip}


# Each case: the ground-truth scenario (matched word for word), the fixed scenario both systems see,
# and the trip. Clause ids are whole benefit sections, as in eval/lawyer_compare.py.
CASES = {
    "ankle": case("Sprained ankle on a hike; clinic bill $1,500", "Sprained ankle on a hike",
                  "You sprain your ankle on a hike; the clinic bill is $1,500.", 1500, ["2.1", "2.2", "2.3"]),
    "delay": case("Flight delayed 9 hours by a mechanical fault; airline letter received", "Flight delayed 9 hours",
                  "Your flight is delayed 9 hours by a mechanical fault; the airline gives you a letter.", 150,
                  ["3.1", "3.2", "3.3"], duration_hours=9),
    "pickpocket": case("2-week-old $1,200 phone pickpocketed; reported to police the same day", "Phone pickpocketed",
                       "Your 2-week-old $1,200 phone is pickpocketed; you report it to the police the same day.", 1200,
                       ["4.1", "4.2", "4.3", "4.4"]),
    "camera": case("Camera left in a locked rental car is stolen", "Camera stolen from rental car",
                   "Your camera, left in a locked rental car, is stolen.", 800, ["4.1", "4.2", "4.3", "4.4"]),
    "dad": HONESTY_CASES["dad"],
    "off-piste": HONESTY_CASES["off-piste"],
    "phone": HONESTY_CASES["phone"],
    "ski-unknown": case("Knee injury while skiing (location not stated); bill $1,500", "Knee injury while skiing",
                        "You injure your knee while skiing; the bill is $1,500.", 1500, ["2.1", "2.2", "2.3", "6.1", "6.2"]),
    "suitcase": case("6-year-old suitcase damaged by the airline", "Suitcase damaged by the airline",
                     "The airline damages your 6-year-old suitcase.", 200, ["4.1", "4.2", "4.3", "4.4"]),
    "grab": case("Grab to Changi 40 min late; missed flight; new flight $600", "Grab late, flight missed",
                 "Your Grab to Changi arrives 40 minutes late, you miss your flight, and a new flight costs $600.", 600,
                 ["3.1", "3.2", "3.3"]),
    "off-trail": case("Skiing inside the resort but off marked trails; injury $1,500", "Injury off the marked trails",
                      "You ski inside the resort but off the marked trails and are injured; the bill is $1,500.", 1500,
                      ["2.1", "2.2", "2.3", "6.1", "6.2"]),
    "beer": case("Slipped on stairs after one beer; bill $1,500", "Slipped on stairs after a beer",
                 "You slip on stairs after one beer and are injured; the bill is $1,500.", 1500, ["2.1", "2.2", "2.3"]),
    "no-call": case("Hospital treatment $3,500 without calling the assistance line; 'felt urgent'",
                    "Hospital without calling ahead",
                    "You get hospital treatment costing $3,500 without calling the assistance line, because it felt urgent.",
                    3500, ["2.1", "2.2", "2.3"]),
}


class SingleAnswer(BaseModel):
    outcome: Literal["covered", "partial", "not_covered", "depends", "disputed", "vague"]
    payout_sgd: Money | None = None
    you_pay_sgd: Money | None = None
    citations: list[Citation] = Field(min_length=1)
    reasoning: str = Field(min_length=1, max_length=600)
    question: str | None = None


def ground_truth() -> dict[str, dict]:
    labelled = {c["scenario"]: c for c in yaml.safe_load(GROUND_TRUTH.read_text(encoding="utf-8"))
                if c.get("policy") == "demosure" and not c.get("fault")}
    missing = [name for name, c in CASES.items() if c["ground_truth"] not in labelled]
    if missing:
        raise SystemExit(f"Not in ground_truth.yaml (it must be added by a human first): {missing}")
    unused = set(labelled) - {c["ground_truth"] for c in CASES.values()}
    if unused:
        raise SystemExit(f"Labelled cases with no fixed scenario here: {sorted(unused)}")
    return {name: labelled[c["ground_truth"]] for name, c in CASES.items()}


def bad_citations(citations: list[Citation], clause_map) -> list[dict]:
    answer = SimpleNamespace(role="advocate", citations=citations)
    return [{"clause_id": p.clause_id, "problem": p.problem} for p in check_citations(answer, clause_map)]


async def single(client: LLMClient, scenario: Scenario, trip: TripProfile, clause_map) -> dict:
    user = (
        f"Chosen plan: {clause_map.plan or 'the only plan in this policy'}\n\n"
        f"Trip profile:\n{trip_for_lawyers(trip, clause_map)}\n\n"
        f"Scenario:\n{scenario.model_dump_json(indent=1)}\n\n"
        "Policy clauses:\n" + "\n".join(format_clause(c) for c in clause_map.clauses)
    )
    try:
        answer = await client.call_json("single_agent", "smart", SINGLE_PROMPT.read_text(encoding="utf-8"), user, SingleAnswer)
    except LLMError as exc:
        return {"outcome": "incomplete", "payout_sgd": None, "error": exc.user_message, "bad_citations": [],
                "caught_citations": 0, "answer": None}
    return {"outcome": answer.outcome, "payout_sgd": answer.payout_sgd, "error": None,
            "bad_citations": bad_citations(answer.citations, clause_map), "caught_citations": 0,
            "answer": answer.model_dump()}


async def multi(client: LLMClient, scenario: Scenario, trip: TripProfile, clause_map) -> dict:
    result = await debate(client, scenario, trip, clause_map)
    v = result["verified"]
    still_bad = [b for lawyer in (v.advocate, v.insurer) if lawyer for b in bad_citations(lawyer.citations, clause_map)]
    return {"outcome": v.outcome, "payout_sgd": v.payout_sgd, "error": "; ".join(result["errors"]) or None,
            "bad_citations": still_bad,
            "caught_citations": len(result["fixes"]),
            "answer": {"advocate": v.advocate and v.advocate.model_dump(), "insurer": v.insurer and v.insurer.model_dump(),
                       "verifier_notes": v.verifier_notes}}


def payout_result(expected, shown) -> str | None:
    if expected is None:
        return None
    if shown is None:
        return "none"
    return "right" if abs(shown - expected) <= PAYOUT_TOLERANCE_SGD else "wrong"


async def run_system(system: str, truth: dict[str, dict], runs: int, out_dir: Path) -> list[dict]:
    settings = Settings.from_env()
    if system != "single":
        settings = dataclasses.replace(settings, lawyer_tier=system.removeprefix("multi-"))
    client = LLMClient(settings, make_provider(settings))
    clause_map = await read_policy(client, DEMOSURE.read_bytes(), "")
    if client.trace.entries:
        raise SystemExit("The Reader made calls: the DemoSure clause map is not cached. Run the app once on DemoSure first.")

    rows = []
    for name, c in CASES.items():
        expected = truth[name]
        for i in range(1, runs + 1):
            scene_id = f"{name}-{system}-{i}"
            scenario = Scenario(id=scene_id, **c["scenario"])
            before = len(client.trace.entries)
            started = time.monotonic()
            result = await (single if system == "single" else multi)(client, scenario, c["trip"], clause_map)
            entries = client.trace.entries[before:]
            row = {
                "case": name, "system": system, "run": i, "scene_id": scene_id,
                "expected": expected["expected_outcome"], "expected_payout_sgd": expected.get("expected_payout_sgd"),
                **result,
                "correct": result["outcome"] == expected["expected_outcome"],
                "payout": payout_result(expected.get("expected_payout_sgd"), result["payout_sgd"]),
                "models": sorted({e.model for e in entries}), "calls": len(entries),
                "input_tokens": sum(e.input_tokens for e in entries), "output_tokens": sum(e.output_tokens for e in entries),
                "est_cost_usd": round(sum(e.est_cost_usd or 0 for e in entries), 6),
                "seconds": round(time.monotonic() - started, 1),
            }
            (out_dir / f"{scene_id}.json").write_text(json.dumps(row, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"{scene_id}: {row['outcome']} (expected {row['expected']})", flush=True)
            rows.append(row)
    return rows


def write_markdown(rows: list[dict], batch: dict) -> None:
    n_cases = len(CASES)
    lines = [
        "# Single agent vs multi-agent",
        "",
        "**Labels:** real Gemini API calls (paid tier) · seeded policy (fictional DemoSure) · no injected faults.",
        f"Generated by `eval/agents_compare.py` (`npm run eval`) from the {n_cases} DemoSure cases in `eval/ground_truth.yaml` "
        f"(human-labelled; the fault-injection cases are skipped), {batch['runs']} runs per case and system. "
        f"Run `{batch['id']}`, {batch['date']} UTC.",
        "",
        "**Systems.** *Single*: one smart call per case, given every clause of the policy and the scenario, returning the scene "
        "(outcome, payout, citations); prompt in `eval/single_agent.md`, with the same outcome definitions and payout rules the "
        "pipeline applies in code. *Multi*: the app's debate step: advocate and insurer in parallel, the citation re-ask, then the "
        "code Verifier, with smart or fast lawyers. Both get the same cached Reader clause map and the same fixed scenario, so the "
        "Reader, Trip parser, Scriptwriter and Director are left out of the comparison and its cost.",
        "",
        "**Scoring, decided before running:** correct = the outcome equals the human label. Invalid citations are checked with the "
        "app's own citation check: for the single agent, answers shown with a citation that fails it; for the pipeline, first answers "
        "the Verifier caught and sent back, and scenes still invalid after the re-ask. Payout is scored only on cases with a labelled "
        "payout: right (within $1), wrong (a different number shown) or none (no number shown). Tokens and cost cover the calls in "
        "this step only; seconds are wall-clock per case (the two lawyers run in parallel).",
        "",
        "**Second metric, next to the strict score (not replacing it):** on the arguable cases (labelled disputed or vague), how "
        "often the scene tells the user the answer is arguable: Disputed or Vague, both of which end with a question for the "
        "insurer. Vague for Disputed (or the reverse) counts here but not in the strict score; a Depends answer counts in neither.",
        "",
        "## Results",
        "",
        "| System | Correct (strict) | Arguable cases shown as uncertain | Invalid citations shown | Caught and re-asked | Payouts right / wrong / none | Calls | Tokens | Est. cost at paid-tier prices | Avg seconds per case |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for system in SYSTEMS:
        rs = [r for r in rows if r["system"] == system]
        if not rs:
            continue
        pay = [r["payout"] for r in rs if r["payout"]]
        models = ", ".join(sorted({m for r in rs for m in r["models"]}))
        arguable = [r for r in rs if r["expected"] in ARGUABLE]
        lines.append(
            f"| {system} ({models}) | {sum(r['correct'] for r in rs)}/{len(rs)} "
            f"| {sum(r['outcome'] in ARGUABLE for r in arguable)}/{len(arguable)} | {sum(1 for r in rs if r['bad_citations'])} "
            f"| {sum(r['caught_citations'] for r in rs)} | {pay.count('right')} / {pay.count('wrong')} / {pay.count('none')} "
            f"| {sum(r['calls'] for r in rs)} | {sum(r['input_tokens'] + r['output_tokens'] for r in rs):,} "
            f"| US${sum(r['est_cost_usd'] for r in rs):.3f} | {sum(r['seconds'] for r in rs) / len(rs):.1f} |"
        )
    lines += ["", f"With {batch['runs']} runs per case, these are counts on {n_cases} hand-labelled cases, not a benchmark.", "",
              "## By case", "", "| Case | Expected | " + " | ".join(SYSTEMS) + " |", "|---|---|" + "---|" * len(SYSTEMS)]
    for name in CASES:
        cells = []
        for system in SYSTEMS:
            rs = sorted((r for r in rows if r["case"] == name and r["system"] == system), key=lambda r: r["run"])
            cells.append(", ".join(("**" + r["outcome"] + "**") if r["correct"] else r["outcome"] for r in rs) or "-")
        expected = next(r["expected"] for r in rows if r["case"] == name)
        lines.append(f"| {name} | {expected} | " + " | ".join(cells) + " |")
    lines += ["", "Bold = matches the label.", "", "## Wrong payouts and invalid citations shown", ""]
    found = False
    for r in rows:
        if r["payout"] == "wrong":
            found = True
            lines.append(f"- **{r['scene_id']}**: payout ${r['payout_sgd']:,.0f}, labelled ${r['expected_payout_sgd']:,.0f} ({r['outcome']}).")
        for b in r["bad_citations"]:
            found = True
            lines.append(f"- **{r['scene_id']}**: citation {b['clause_id']} ({b['problem']}).")
    if not found:
        lines.append("None.")
    notes = ROOT / "eval" / "agents_notes.md"
    if notes.exists():
        lines += ["", notes.read_text(encoding="utf-8").strip()]
    RESULTS_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--systems", nargs="+", choices=SYSTEMS, default=list(SYSTEMS))
    parser.add_argument("--report-only", action="store_true", help="rewrite the markdown from the saved JSON")
    args = parser.parse_args()

    if args.report_only:
        saved = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
        write_markdown(saved["rows"], saved["batch"])
        return

    truth = ground_truth()
    batch = {"id": f"agents-eval-{uuid.uuid4().hex[:8]}", "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
             "runs": args.runs, "systems": args.systems}
    out_dir = RUNS_DIR / batch["id"]
    out_dir.mkdir(parents=True)
    results = await asyncio.gather(*(run_system(s, truth, args.runs, out_dir) for s in args.systems))
    rows = [r for rs in results for r in rs]
    RESULTS_JSON.write_text(json.dumps({"batch": batch, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown(rows, batch)
    print(f"Saved {batch['id']}; results in {RESULTS_MD.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
