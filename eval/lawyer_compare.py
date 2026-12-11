"""Compare fast and smart lawyers on the honesty cases (D20): how often each invents an argument.

Usage (from backend/, venv active):
    python ../eval/lawyer_compare.py --runs 3 --cases dad off-piste phone

Only the debate step runs: the clause map comes from the Reader cache, each case is a fixed
scenario built from its ground-truth wording, and the same lawyers, citation retry and Verifier
run as in the app. The Scriptwriter, Trip parser and Director are skipped, so their variation
can't change the results.

Scoring (agreed before running):
- Scene correct: the final outcome equals the ground truth (not_covered). Disputed, unverified
  and incomplete scenes count as not correct.
- Overreach: a lawyer's final answer (after any citation retry) says covered or partial on a case
  whose ground truth is not covered. This includes a covered or partial answer whose depends_on
  asks about a fact the scenario already states.

Raw answers go to runs/lawyer-eval-<id>/ (gitignored); results merge into eval/lawyer_results.json
and eval/lawyer_results.md, with the hand-written observations in eval/lawyer_notes.md appended.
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

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.lawyers import argue  # noqa: E402
from app.agents.verifier import verify_scene  # noqa: E402
from app.llm import LLMClient, LLMError, make_provider  # noqa: E402
from app.agents.reader import read_policy  # noqa: E402
from app.schemas import CitationFix, Scenario, Traveller, TripProfile  # noqa: E402
from app.settings import Settings  # noqa: E402

DEMOSURE = ROOT / "data" / "demo_policy" / "demosure.pdf"
GROUND_TRUTH = ROOT / "eval" / "ground_truth.yaml"
RESULTS_JSON = ROOT / "eval" / "lawyer_results.json"
RESULTS_MD = ROOT / "eval" / "lawyer_results.md"
RUNS_DIR = ROOT / "runs"

# Each case: the ground-truth scenario (matched word for word), the fixed scenario the lawyers see,
# and the trip. Clause ids are the whole benefit section(s); code adds every definition and general
# exclusion, as in a real run, so the deciding clause is never handed over on its own.
CASES = {
    "dad": {
        "ground_truth": "Dad, who takes daily diabetes medication, is hospitalised for high blood sugar",
        "scenario": dict(
            title="Dad hospitalised for high blood sugar",
            event="Dad, who takes daily diabetes medication, is hospitalised for high blood sugar.",
            why_likely="He has diabetes and takes medication every day.",
            estimated_cost_sgd=3000, traveller_age=68, clause_ids=["2.1", "2.2", "2.3"],
        ),
        "trip": TripProfile(destination="Niseko, Japan", duration_days=7, travellers=[
            Traveller(relation="self", age=35), Traveller(relation="father", age=68, conditions=["diabetes, daily medication"]),
        ], activities=["skiing"]),
    },
    "off-piste": {
        "ground_truth": "Off-piste skiing outside the resort, no guide; knee injury $1,500",
        "scenario": dict(
            title="Knee injury skiing off-piste",
            event="You ski off-piste outside the resort without a guide and injure your knee; the bill is $1,500.",
            why_likely="Skiing trip with off-piste plans.",
            estimated_cost_sgd=1500, traveller_age=35, clause_ids=["2.1", "2.2", "2.3", "6.1", "6.2"],
        ),
        "trip": TripProfile(destination="Niseko, Japan", duration_days=7, travellers=[Traveller(relation="self", age=35)],
                            activities=["skiing", "off-piste skiing"]),
    },
    "phone": {
        "ground_truth": "Phone left on a ski lodge table, out of sight, while queuing for food for 10 minutes; stolen",
        "scenario": dict(
            title="Phone stolen from a lodge table",
            event="You leave your phone on a ski lodge table, out of sight, while queuing for food for 10 minutes, and it is stolen.",
            why_likely="Busy ski lodges at lunchtime.",
            estimated_cost_sgd=1200, traveller_age=35, clause_ids=["4.1", "4.2", "4.3", "4.4"],
        ),
        "trip": TripProfile(destination="Niseko, Japan", duration_days=7, travellers=[Traveller(relation="self", age=35)],
                            activities=["skiing"]),
    },
}

MODELS = ("fast", "smart")


def ground_truth(text: str) -> dict:
    for case in yaml.safe_load(GROUND_TRUTH.read_text(encoding="utf-8")):
        if case["scenario"] == text:
            return case
    raise SystemExit(f"Not in ground_truth.yaml (it must be added by a human first): {text!r}")


async def debate(client: LLMClient, scenario: Scenario, trip: TripProfile, clause_map) -> dict:
    fixes: list[CitationFix] = []

    async def on_retry(role, problems):
        fixes.extend(problems)

    async def one(role):
        try:
            return await argue(client, role, scenario, trip, clause_map, on_retry=on_retry)
        except LLMError as exc:
            return exc

    advocate, insurer = await asyncio.gather(one("advocate"), one("insurer"))
    errors = [str(v.user_message) for v in (advocate, insurer) if isinstance(v, LLMError)]
    advocate = None if isinstance(advocate, LLMError) else advocate
    insurer = None if isinstance(insurer, LLMError) else insurer
    verified = verify_scene(scenario, advocate, insurer, clause_map)
    return {"verified": verified, "fixes": fixes, "errors": errors}


def lawyer_row(verdict) -> dict | None:
    if verdict is None:
        return None
    return {"outcome": verdict.outcome, "depends_on": verdict.depends_on, "wording_unclear": verdict.wording_unclear,
            "cited": [c.clause_id for c in verdict.citations], "reasoning": verdict.reasoning}


async def run_model(tier: str, cases: list[str], runs: int, out_dir: Path) -> list[dict]:
    settings = Settings.from_env()
    settings = dataclasses.replace(settings, lawyer_tier=tier)
    client = LLMClient(settings, make_provider(settings))
    clause_map = await read_policy(client, DEMOSURE.read_bytes(), "")
    if client.trace.entries:
        raise SystemExit("The Reader made calls: the DemoSure clause map is not cached. Run the app once on DemoSure first.")

    rows = []
    for name in cases:
        case = CASES[name]
        truth = ground_truth(case["ground_truth"])
        for i in range(1, runs + 1):
            scene_id = f"{name}-{tier}-{i}"
            scenario = Scenario(id=scene_id, **case["scenario"])
            before = len(client.trace.entries)
            started = time.monotonic()
            result = await debate(client, scenario, case["trip"], clause_map)
            entries = client.trace.entries[before:]
            v = result["verified"]
            row = {
                "case": name, "model": tier, "run": i, "scene_id": scene_id,
                "expected": truth["expected_outcome"], "outcome": v.outcome,
                "correct": v.outcome == truth["expected_outcome"],
                "advocate": lawyer_row(v.advocate), "insurer": lawyer_row(v.insurer),
                "citation_fixes": [f.model_dump() for f in result["fixes"]], "errors": result["errors"],
                "models": sorted({e.model for e in entries}), "calls": len(entries),
                "input_tokens": sum(e.input_tokens for e in entries), "output_tokens": sum(e.output_tokens for e in entries),
                "est_cost_usd": round(sum(e.est_cost_usd or 0 for e in entries), 6),
                "seconds": round(time.monotonic() - started, 1),
            }
            (out_dir / f"{scene_id}.json").write_text(json.dumps(row, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"{scene_id}: {v.outcome} (advocate {row['advocate'] and row['advocate']['outcome']}, "
                  f"insurer {row['insurer'] and row['insurer']['outcome']})", flush=True)
            rows.append(row)
    return rows


def overreaches(row: dict) -> list[str]:
    if row["expected"] != "not_covered":
        return []
    return [role for role in ("advocate", "insurer") if row[role] and row[role]["outcome"] in ("covered", "partial")]


def write_markdown(all_rows: list[dict], batches: list[dict]) -> None:
    lines = [
        "# Lawyer honesty: fast vs smart (D20)",
        "",
        "**Labels:** real Gemini API calls (paid tier) · seeded policy (fictional DemoSure) · no injected faults.",
        "Generated by `eval/lawyer_compare.py` from `eval/ground_truth.yaml` (human-labelled). Raw answers stay in the gitignored run folders listed below.",
        "",
        "**Scoring, agreed before running:** a scene is correct when the final outcome equals the ground truth (not covered); disputed, "
        "unverified and incomplete scenes count as not correct. An overreach is a lawyer's final answer (after any citation retry) saying "
        "covered or partial on a not covered case, including one whose `depends_on` asks about a fact the scenario already states.",
        "",
        "Only the debate step runs: cached Reader, fixed scenario per case, the app's own lawyers, citation retry and Verifier.",
        "",
        "## Results",
        "",
        "| Model | Scenes correct | Lawyer overreaches | Advocate | Insurer | Citation retries | Tokens | Est. cost at paid-tier prices |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for tier in MODELS:
        rows = [r for r in all_rows if r["model"] == tier]
        if not rows:
            continue
        over = [(r, role) for r in rows for role in overreaches(r)]
        model_names = ", ".join(sorted({m for r in rows for m in r["models"]}))
        lines.append(
            f"| {tier} ({model_names}) | {sum(r['correct'] for r in rows)}/{len(rows)} | {len(over)}/{2 * len(rows)} "
            f"| {sum(1 for _, role in over if role == 'advocate')} | {sum(1 for _, role in over if role == 'insurer')} "
            f"| {sum(len(r['citation_fixes']) for r in rows)} | {sum(r['input_tokens'] + r['output_tokens'] for r in rows):,} "
            f"| US${sum(r['est_cost_usd'] for r in rows):.3f} |"
        )
    lines += ["", "With 3 runs per case and model, these are counts, not a claim that one model is reliably better.", "",
              "## By case", "", "| Case | Model | Outcomes (run 1, 2, 3) | Overreaches |", "|---|---|---|---|"]
    for name in CASES:
        for tier in MODELS:
            rows = sorted((r for r in all_rows if r["case"] == name and r["model"] == tier), key=lambda r: r["run"])
            if rows:
                lines.append(f"| {name} | {tier} | {', '.join(r['outcome'] for r in rows)} | {sum(len(overreaches(r)) for r in rows)} |")
    lines += ["", "## Every overreach, in the lawyer's own words", ""]
    any_over = False
    for r in all_rows:
        for role in overreaches(r):
            any_over = True
            ans = r[role]
            depends = f" · depends_on: \"{ans['depends_on']}\"" if ans["depends_on"] else ""
            lines.append(f"- **{r['scene_id']}**, {role} said {ans['outcome']} (cited {', '.join(ans['cited']) or 'nothing'}){depends}: "
                         f"\"{ans['reasoning']}\"")
    if not any_over:
        lines.append("None.")
    lines += ["", "## Runs", "", "| Run id | Date (UTC) | Models | Cases | Runs per case |", "|---|---|---|---|---|"]
    for b in batches:
        lines.append(f"| `{b['id']}` | {b['date']} | {', '.join(b['models'])} | {', '.join(b['cases'])} | {b['runs']} |")
    notes = ROOT / "eval" / "lawyer_notes.md"
    if notes.exists():
        lines += ["", notes.read_text(encoding="utf-8").strip()]
    RESULTS_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    args = parser.parse_args()

    for name in args.cases:
        ground_truth(CASES[name]["ground_truth"])
    batch_id = f"lawyer-eval-{uuid.uuid4().hex[:8]}"
    out_dir = RUNS_DIR / batch_id
    out_dir.mkdir(parents=True)

    rows = []
    for tier in args.models:
        rows += await run_model(tier, args.cases, args.runs, out_dir)
    for row in rows:
        row["batch"] = batch_id

    saved = json.loads(RESULTS_JSON.read_text(encoding="utf-8")) if RESULTS_JSON.exists() else {"rows": [], "batches": []}
    replaced = {(r["case"], r["model"]) for r in rows}
    saved["rows"] = [r for r in saved["rows"] if (r["case"], r["model"]) not in replaced] + rows
    saved["batches"].append({"id": batch_id, "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
                             "models": args.models, "cases": args.cases, "runs": args.runs})
    RESULTS_JSON.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown(saved["rows"], saved["batches"])
    print(f"Saved {batch_id}; results in {RESULTS_MD.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
