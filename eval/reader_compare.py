"""Compare Reader setups on one policy and score them on a hand-made checklist.

Usage (from backend/, venv active):
    python ../eval/reader_compare.py ../data/policies/singlife.pdf --plan Plus --checklist singlife-plus --out <folder outside the repo>

Setups:
    D+  fast model copies texts in parallel chunks, smart model reads the numbers

Earlier one-call and unchunked setups (A, B, D) are recorded in docs/decisions.md (D15).
Clause maps contain policy text, so --out must not be inside the repo.
"""

import argparse
import asyncio
import dataclasses
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.agents.reader import detect_plans, read_policy  # noqa: E402
from app.llm import LLMClient, LLMError, make_provider  # noqa: E402
from app.pdf import extract_pages  # noqa: E402
from app.schemas import Clause, ClauseMap  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.text import normalise_for_match as norm  # noqa: E402

SETUPS = {
    "D+": {"reader_tier": "fast", "reader_numbers_tier": "smart"},
}


def find(cm: ClauseMap, needle: str, types: tuple[str, ...] = ()) -> list[Clause]:
    n = norm(needle)
    return [c for c in cm.clauses if n in norm(c.text) and (not types or c.type in types)]


def has_max(clauses: list[Clause], value: float) -> bool:
    return any(c.max_sgd == value for c in clauses)


# Singlife, Plus plan. Expected values were filled in by hand from the policy wording.
SINGLIFE_PLUS_CHECKS = [
    ("S16 travel delay: 100 per 6h, max 1,000",
     lambda cm: any(c.amount_sgd == 100 and c.per_hours == 6 and c.max_sgd == 1000
                    for c in find(cm, "every full consecutive 6-hour period"))),
    # The policy contradicts itself: the summary table says S$600 per article for Plus, but the
    # clause text on PDF page 32 says S$700 (the Prestige figure). A correct Reader refuses to guess.
    ("S19 baggage: per article null (policy contradicts itself: table S$600 vs clause S$700), max 5,000",
     lambda cm: any(c.amount_sgd is None and c.max_sgd == 5000
                    for c in find(cm, "personal belongings or baggage during Your Trip"))),
    ("S20 valuables: max 750",
     lambda cm: has_max(find(cm, "Valuables and Personal Money during Your Trip"), 750)),
    ("S22 credit card: not covered on Plus",
     lambda cm: any(c.not_covered_on_plan for c in find(cm, "fraudulent use of Your credit card"))),
    ("S6a hospital income: 200 per 24h, max 30,000",
     lambda cm: any(c.amount_sgd == 200 and c.per_hours == 24 and c.max_sgd == 30000
                    for c in find(cm, "hospitalisation in a standard ward overseas"))),
    ("S4a overseas medical: max 1,000,000",
     lambda cm: has_max(find(cm, "including rescue services to take You to hospital"), 1_000_000)),
    ("Def Public Transport: exact, 'does not include taxis'",
     lambda cm: bool(find(cm, "This does not include taxis", ("definition",)))),
    ("Def Unattended: exact, 'locked boot/trunk'",
     lambda cm: bool(find(cm, "in a locked boot/trunk of a locked vehicle", ("definition",)))),
    ("General Exceptions (12): 'non-prescription drugs'",
     lambda cm: bool(find(cm, "alcohol or non-prescription drugs or medications"))),
    ("No clauses dropped by the grounding check",
     lambda cm: not cm.dropped_clause_ids),
]

# FWD, Business plan. Expected values were filled in by hand and verified against the PDF.
FWD_BUSINESS_CHECKS = [
    ("Travel delay: 50 per 3h, max 800",
     lambda cm: any(c.amount_sgd == 50 and c.per_hours == 3 and c.max_sgd == 800
                    for c in find(cm, "each interval of 3 or 6 continuous hours"))),
    # Per-item limits differ by item type (laptop, phone, jewellery, other items), so one amount
    # can't hold them. A correct Reader leaves it empty and lists the limits in limits_note.
    ("Baggage: per item null with limits_note (limits vary by item type), max 5,000",
     lambda cm: any(c.amount_sgd is None and c.max_sgd == 5000 and c.limits_note
                    for c in find(cm, "baggage or personal belongings are stolen or accidentally"))),
    ("Medical expenses overseas: max 500,000",
     lambda cm: has_max(find(cm, "need to get medically necessary treatment there"), 500_000)),
    ("Daily hospital cash overseas: 200 per 24h, max 8,000",
     lambda cm: any(c.amount_sgd == 200 and c.per_hours == 24 and c.max_sgd == 8000
                    for c in find(cm, "confined to an overseas hospital"))),
    # The "if you:" bullets become separate condition clauses, so match the benefit clause by section.
    ("Car rental excess: max 500",
     lambda cm: any(c.max_sgd == 500 and c.type == "benefit" and "car rental excess" in norm(c.section + " " + c.id.replace("-", " "))
                    for c in cm.clauses)),
    ("Def Scheduled public transport: 'excludes any taxis, private hire vehicles'",
     lambda cm: bool(find(cm, "This excludes any taxis, private hire vehicles", ("definition",)))),
    ("Def Extreme sport: includes 'off-piste skiing'",
     lambda cm: bool(find(cm, "off-piste skiing", ("definition",)))),
    ("Alcohol exclusion: exact text",
     lambda cm: bool(find(cm, "under the influence of alcohol, drugs, or other substance"))),
    ("Def Pre-existing medical condition: '12 months before the start of your trip'",
     lambda cm: bool(find(cm, "during the 12 months before the start of your trip", ("definition",)))),
    ("No clauses dropped by the grounding check",
     lambda cm: not cm.dropped_clause_ids),
]

CHECKLISTS = {"singlife-plus": SINGLIFE_PLUS_CHECKS, "fwd-business": FWD_BUSINESS_CHECKS}


async def run_setup(name: str, base: Settings, pdf_bytes: bytes, plan: str, out: Path, checks: list) -> dict:
    settings = dataclasses.replace(base, **SETUPS[name])
    client = LLMClient(settings, make_provider(settings))
    started = time.perf_counter()
    error = ""
    clause_map = None
    try:
        plans = await detect_plans(client, extract_pages(pdf_bytes))
        with tempfile.TemporaryDirectory() as cache:
            clause_map = await read_policy(
                client, pdf_bytes, plan, plans=plans.plans, table_pages=plans.table_pages, cache_dir=Path(cache),
            )
    except LLMError as exc:
        error = f"{type(exc).__name__}: {exc}"
    seconds = round(time.perf_counter() - started)

    results = [(label, bool(clause_map) and check(clause_map)) for label, check in checks]
    calls = {"smart": 0, "fast": 0}
    for e in client.trace.entries:
        tier = "smart" if e.model == settings.smart.model else "fast"
        calls[tier] += 1
    if clause_map:
        (out / f"setup_{name}.json").write_text(clause_map.model_dump_json(indent=2), encoding="utf-8")
    (out / f"setup_{name}_trace.json").write_text(json.dumps(client.trace.to_json(), indent=1), encoding="utf-8")
    return {
        "setup": name,
        "score": sum(ok for _, ok in results),
        "checks": results,
        "seconds": seconds,
        "smart_calls": calls["smart"],
        "fast_calls": calls["fast"],
        "clauses": len(clause_map.clauses) if clause_map else 0,
        "tokens": client.trace.totals(),
        "error": error,
    }


def rescore(saved: Path, checklist: str) -> None:
    """Score a saved clause map again without any LLM call (for checklist fixes)."""
    clause_map = ClauseMap.model_validate_json(saved.read_text(encoding="utf-8"))
    results = [(label, check(clause_map)) for label, check in CHECKLISTS[checklist]]
    print(f"Rescored {saved.name}: {sum(ok for _, ok in results)}/10")
    for label, ok in results:
        print(f"   {'PASS' if ok else 'fail'}  {label}")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rescore", type=Path, help="score a saved clause map JSON instead of running the Reader")
    parser.add_argument("--setups", default="D+")
    parser.add_argument("--checklist", choices=sorted(CHECKLISTS), required=True)
    args = parser.parse_args()

    if args.rescore:
        rescore(args.rescore, args.checklist)
        return 0
    repo = Path(__file__).resolve().parents[1]
    if args.out.resolve().is_relative_to(repo):
        print("--out must be outside the repo: clause maps contain policy text")
        return 1
    args.out.mkdir(parents=True, exist_ok=True)

    base = Settings.from_env()
    pdf_bytes = args.pdf.read_bytes()
    rows = []
    for name in args.setups.split(","):
        row = await run_setup(name, base, pdf_bytes, args.plan, args.out, CHECKLISTS[args.checklist])
        rows.append(row)
        print(f"\nSetup {name}: {row['score']}/10 | {row['seconds']}s | smart {row['smart_calls']} | "
              f"fast {row['fast_calls']} | {row['clauses']} clauses {row['error']}", flush=True)
        for label, ok in row["checks"]:
            print(f"   {'PASS' if ok else 'fail'}  {label}")
    (args.out / "summary.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
