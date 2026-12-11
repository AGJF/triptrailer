"""Orchestrator: runs the agents in order and streams progress events.

[Reader ∥ Trip parser] → Scriptwriter → per scenario in parallel [Advocate ∥ Insurer] → Verifier → Director

Events are plain dicts with a "type": stage_started, stage_done, retry, scene_verified, scene_ready,
error or done. One failing scenario becomes an "incomplete" scene; the rest of the run carries on.
"""

import asyncio
import hashlib
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

from app.agents.director import assemble_scene, direct_or_fallback
from app.agents.lawyers import argue
from app.agents.reader import CACHE_DIR, NotTravelPolicy, read_policy
from app.agents.scriptwriter import write_scenarios
from app.agents.trip_parser import EmptyTrip, parse_trip
from app.agents.verifier import verify_scene
from app.llm import OVERLOADED_MESSAGE, LLMClient, LLMError, TransientError
from app.pdf import PdfError
from app.schemas import CitationFix, ClauseMap, RunLabels, RunResult, Scenario, TripProfile, VerifiedScene

Emit = Callable[..., Awaitable[None]]
USER_ERRORS = (PdfError, NotTravelPolicy, EmptyTrip, LLMError)
STAGE_OF_ROLE = {
    "reader": "reader", "reader_fix": "reader", "reader_numbers": "reader", "trip_parser": "trip_parser",
    "scriptwriter": "scriptwriter", "advocate": "debates", "insurer": "debates", "director": "director",
}


async def _debate(client: LLMClient, scenario: Scenario, trip: TripProfile, clause_map: ClauseMap, emit: Emit) -> VerifiedScene:
    fixes: list[CitationFix] = []

    async def on_retry(role, problems):
        fixes.extend(problems)
        await emit("retry", stage="debates", scenario_id=scenario.id, role=role,
                   message=f"Verifier rejected the {role}'s citation; asking again",
                   problems=[p.message for p in problems])

    failures: list[str] = []

    async def one(role):
        try:
            return await argue(client, role, scenario, trip, clause_map, on_retry=on_retry)
        except LLMError as exc:
            failures.append(f"The {role} agent failed: {exc.user_message}")
            await emit("retry", stage="debates", scenario_id=scenario.id, role=role, message=exc.user_message)
            return None

    advocate, insurer = await asyncio.gather(one("advocate"), one("insurer"))
    verified = verify_scene(scenario, advocate, insurer, clause_map)
    if verified.outcome == "incomplete" and failures:
        verified = verified.model_copy(update={"verifier_notes": failures})
    return verified.model_copy(update={"citation_fixes": fixes})


async def _run(
    client: LLMClient, pdf_bytes: bytes, plan: str, trip_text: str, emit: Emit,
    plans: list[str] | None, table_pages: list[int] | None, plan_assumed: bool,
    cache_dir: Path | None, labels: RunLabels,
) -> RunResult:
    async def on_busy(role: str, message: str) -> None:
        await emit("retry", kind="busy", stage=STAGE_OF_ROLE.get(role, "debates"), role=role, message=message)

    client.on_retry = on_busy
    await emit("stage_started", stage="reader")
    await emit("stage_started", stage="trip_parser")

    cached: list[str] = []

    async def reader():
        clause_map = await read_policy(client, pdf_bytes, plan, plans=plans, table_pages=table_pages,
                                       plan_assumed=plan_assumed, cache_dir=cache_dir, cached=cached)
        if clause_map.numbers_fallback:
            await emit("retry", stage="reader", role="reader",
                       message="Gemini's main model is overloaded, so the backup model read the numbers")
        await emit("stage_done", stage="reader", clauses=len(clause_map.clauses))
        return clause_map

    async def trip_parser():
        trip = await parse_trip(client, trip_text)
        await emit("stage_done", stage="trip_parser", destination=trip.destination)
        return trip

    clause_map, trip = await asyncio.gather(reader(), trip_parser())

    await emit("stage_started", stage="scriptwriter")
    scenarios = await write_scenarios(client, trip, clause_map)
    await emit("stage_done", stage="scriptwriter", scenarios=[{"id": s.id, "title": s.title} for s in scenarios])

    await emit("stage_started", stage="debates", total=len(scenarios))
    done = 0

    async def debate(scenario):
        nonlocal done
        verified = await _debate(client, scenario, trip, clause_map, emit)
        done += 1
        await emit("scene_verified", stage="debates", scenario_id=scenario.id, outcome=verified.outcome,
                   done=done, total=len(scenarios))
        return verified

    verified = await asyncio.gather(*(debate(s) for s in scenarios))
    await emit("stage_done", stage="debates")
    await emit("stage_done", stage="verifier", outcomes={v.scenario.id: v.outcome for v in verified})

    await emit("stage_started", stage="director")
    directions = await direct_or_fallback(client, list(verified), trip.destination)
    scenes = [assemble_scene(v, directions[v.scenario.id], clause_map, trip.destination) for v in verified]
    await emit("stage_done", stage="director")
    for scene in scenes:
        await emit("scene_ready", scene=scene.model_dump())

    return RunResult(
        policy_name=clause_map.policy_name, plan=clause_map.plan, plan_assumed=clause_map.plan_assumed,
        trip=trip, scenes=scenes, labels=labels, fallbacks=sorted(set(client.fallbacks)),
        trace_by_role=client.trace.by_role(), trace_totals=client.trace.totals(), cached=cached,
        pdf_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
    )


async def run_pipeline(
    client: LLMClient,
    pdf_bytes: bytes,
    plan: str,
    trip_text: str,
    plans: list[str] | None = None,
    table_pages: list[int] | None = None,
    plan_assumed: bool = False,
    cache_dir: Path | None = CACHE_DIR,
    labels: RunLabels | None = None,
) -> AsyncIterator[dict]:
    """Yield progress events, ending with one "done" (with the result) or one "error"."""
    labels = labels or RunLabels(mode="live", source="real")
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def emit(type_: str, **data) -> None:
        await queue.put({"type": type_, "mode": labels.mode, **data})

    async def work() -> None:
        try:
            result = await _run(client, pdf_bytes, plan, trip_text, emit, plans, table_pages, plan_assumed,
                                cache_dir, labels)
            await emit("done", result=result.model_dump())
        except USER_ERRORS as exc:
            message = OVERLOADED_MESSAGE if isinstance(exc, TransientError) else exc.user_message
            await emit("error", error=type(exc).__name__, message=message)
        except Exception as exc:  # noqa: BLE001 - the stream must always end with an event
            await emit("error", error=type(exc).__name__, message="Something went wrong. Please try again.")
        finally:
            await queue.put(None)

    task = asyncio.create_task(work())
    while (event := await queue.get()) is not None:
        yield event
    await task


async def _cli(pdf_path: Path, plan: str, trip_text: str) -> int:
    """Run the whole pipeline on a PDF and print each event (python -m app.pipeline <pdf> --trip "...")."""
    import json

    from app.agents.reader import detect_plans
    from app.llm import make_provider
    from app.pdf import extract_pages
    from app.settings import Settings

    settings = Settings.from_env()
    client = LLMClient(settings, make_provider(settings))
    pdf_bytes = pdf_path.read_bytes()
    detected = await detect_plans(client, extract_pages(pdf_bytes))
    async for event in run_pipeline(client, pdf_bytes, plan, trip_text, plans=detected.plans,
                                     table_pages=detected.table_pages):
        if event["type"] == "done":
            for scene in event["result"]["scenes"]:
                money = scene["money"]
                print(f"\n[{scene['outcome'].upper()}] {scene['label'] or ''} {scene['setting']} | {scene['caption']}")
                print(f"   cost {money['estimated_cost_sgd']} | insurer pays {money['insurer_pays_sgd']} | you pay {money['you_pay_sgd']}")
                for c in scene["clauses"]:
                    print(f"   clause {c['id']} (PDF page {c['page']}): {c['quote'][:80]!r}")
                for note in scene["notes"]:
                    print(f"   note: {note}")
                if scene["depends_on"]:
                    print(f"   depends on: {scene['depends_on']}")
                if scene["dispute"]:
                    print(f"   debate: {scene['dispute']['advocate_bubble']!r} vs {scene['dispute']['insurer_bubble']!r}")
                    print(f"   ask insurer: {scene['dispute']['insurer_question']}")
                for step in scene["do_now"]:
                    print(f"   do now: {step}")
            print("\ntrace:", json.dumps(event["result"]["trace_totals"]))
            for entry in client.trace.entries:
                if entry.outcome != "ok":
                    print(f"   {entry.role} attempt {entry.attempt}: {entry.outcome}: {entry.error[:400]}")
        else:
            detail = {k: v for k, v in event.items() if k not in ("type", "mode", "scene")}
            print(f"{event['type']:<15} {json.dumps(detail, ensure_ascii=False)[:150]}")
    return 0


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--plan", default="")
    parser.add_argument("--trip", required=True)
    args = parser.parse_args()
    sys.exit(asyncio.run(_cli(args.pdf, args.plan, args.trip)))
