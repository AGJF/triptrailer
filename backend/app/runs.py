"""Running, recording and replaying pipeline runs.

Every run's events are kept in memory while it streams (so a browser can reconnect and resume
from the last event it saw) and recorded to runs/<run_id>/: events.jsonl (with the time of each
event), result.json and trace.json. A recorded run can be replayed with its original timing,
which is how the no-API-key sample works.
"""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.settings import REPO_ROOT

RUNS_DIR = REPO_ROOT / "runs"
SAMPLE_DIR = RUNS_DIR / "sample"
KEEPALIVE_SECONDS = 15


@dataclass
class Run:
    id: str
    events: list[dict] = field(default_factory=list)
    done: bool = False
    started: float = field(default_factory=time.monotonic)
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    def add(self, event: dict) -> None:
        self.events.append({**event, "t": round(time.monotonic() - self.started, 3)})
        if event["type"] in ("done", "error"):
            self.done = True
        self.changed.set()


class RunStore:
    def __init__(self, runs_dir: Path | None = RUNS_DIR):
        self.runs: dict[str, Run] = {}
        self.runs_dir = runs_dir

    def create(self) -> Run:
        run = Run(id=uuid.uuid4().hex[:12])
        self.runs[run.id] = run
        return run

    async def consume(self, run: Run, events: AsyncIterator[dict], trace: Callable[[], list[dict]]) -> None:
        """Store each event as it arrives, then record the finished run (trace is read at the end)."""
        async for event in events:
            run.add(event)
        self.record(run, trace())

    def record(self, run: Run, trace: list[dict]) -> None:
        if self.runs_dir is None:
            return
        folder = self.runs_dir / run.id
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "events.jsonl").open("w", encoding="utf-8") as f:
            for event in run.events:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        result = next((e["result"] for e in run.events if e["type"] == "done"), None)
        if result is not None:
            (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        (folder / "trace.json").write_text(json.dumps(trace, indent=1), encoding="utf-8")


async def stream(run: Run, start: int = 0) -> AsyncIterator[tuple[int, dict | None]]:
    """Yield (index, event) from `start` on, waiting for new events until the run is done.

    A None event is a keep-alive, sent when nothing has happened for a while.
    """
    index = start
    while True:
        while index < len(run.events):
            yield index, run.events[index]
            index += 1
        if run.done:
            return
        run.changed.clear()
        try:
            await asyncio.wait_for(run.changed.wait(), timeout=KEEPALIVE_SECONDS)
        except TimeoutError:
            yield index, None


def load_recording(folder: Path) -> list[dict]:
    path = folder / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


async def replay(events: list[dict], speed: float = 1.0, start: int = 0) -> AsyncIterator[tuple[int, dict]]:
    """Yield a recorded run's events with their original gaps (divided by `speed`), marked as replay."""
    previous = events[start - 1]["t"] if start > 0 else 0.0
    for index in range(start, len(events)):
        event = events[index]
        gap = max(0.0, event.get("t", previous) - previous) / max(speed, 0.01)
        if gap:
            await asyncio.sleep(gap)
        previous = event.get("t", previous)
        replayed = {**event, "mode": "replay"}
        if replayed["type"] == "done":
            result = replayed["result"]
            replayed["result"] = {**result, "labels": {**result.get("labels", {}), "mode": "replay"}}
        yield index, replayed
