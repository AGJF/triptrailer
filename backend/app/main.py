"""HTTP API: upload a policy, start a run, stream its progress (SSE), and replay the recorded sample."""

import asyncio
import hashlib
import json
import re
import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.reader import CACHE_DIR, NotTravelPolicy, detect_plans
from app.llm import OVERLOADED_MESSAGE, LLMClient, LLMError, TransientError, make_provider
from app.pdf import PdfError, extract_pages
from app.pipeline import run_pipeline
from app.runs import SAMPLE_DIR, RunStore, load_recording, replay, stream
from app.schemas import RunLabels, RunResult
from app.settings import REPO_ROOT, Settings

DEMOSURE_PDF = REPO_ROOT / "data" / "demo_policy" / "demosure.pdf"
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
MAX_UPLOADS_KEPT = 20
RUN_ID = re.compile(r"[0-9a-f]{12}")
NO_KEY_MESSAGE = "Live mode needs an API key. Watch the recorded sample instead."


class StartRun(BaseModel):
    upload_id: str
    plan: str = ""
    plan_assumed: bool = False
    trip: str = Field(min_length=1, max_length=1000)


def create_app(
    settings: Settings | None = None,
    client_factory: Callable[[Settings], LLMClient] | None = None,
    store: RunStore | None = None,
    sample_dir: Path = SAMPLE_DIR,
    cache_dir: Path | None = CACHE_DIR,
) -> FastAPI:
    settings = settings or Settings.from_env()
    client_factory = client_factory or (lambda s: LLMClient(s, make_provider(s)))
    store = store or RunStore()
    uploads: OrderedDict[str, dict] = OrderedDict()
    tasks: set[asyncio.Task] = set()
    demosure_hash = hashlib.sha256(DEMOSURE_PDF.read_bytes()).hexdigest() if DEMOSURE_PDF.exists() else ""
    app = FastAPI(title="TripTrailer")

    def live_or_503() -> None:
        if not settings.has_api_key:
            raise HTTPException(503, {"error": "NoApiKey", "message": NO_KEY_MESSAGE})

    def sample_labels() -> dict | None:
        """The recorded sample's own labels (as a replay), so the badges are right before its result arrives."""
        result = sample_dir / "result.json"
        if not result.exists():
            return None
        labels = RunResult.model_validate_json(result.read_text(encoding="utf-8")).labels
        return labels.model_copy(update={"mode": "replay"}).model_dump()

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "live": settings.has_api_key, "sample": (sample_dir / "events.jsonl").exists(),
                "sample_pdf_sha256": demosure_hash or None, "sample_labels": sample_labels()}

    @app.post("/api/uploads")
    async def upload(pdf: UploadFile = File(...)) -> dict:
        """Check the PDF and detect its plans. The PDF is kept in memory only, never written to disk."""
        data = await pdf.read()
        try:
            pages = extract_pages(data)
        except PdfError as exc:
            raise HTTPException(400, {"error": type(exc).__name__, "message": exc.user_message}) from exc
        live_or_503()
        client = client_factory(settings)
        try:
            plans = await detect_plans(client, pages)
        except NotTravelPolicy as exc:
            raise HTTPException(422, {"error": "NotTravelPolicy", "message": exc.user_message}) from exc
        except LLMError as exc:
            # Retries are over by now, so a busy service gets the final message, not "Retrying…".
            message = OVERLOADED_MESSAGE if isinstance(exc, TransientError) else exc.user_message
            raise HTTPException(502, {"error": type(exc).__name__, "message": message}) from exc
        upload_id = uuid.uuid4().hex[:12]
        uploads[upload_id] = {"pdf": data, "plans": plans.plans, "table_pages": plans.table_pages,
                              "trace": list(client.trace.entries)}
        while len(uploads) > MAX_UPLOADS_KEPT:
            uploads.popitem(last=False)
        seeded = hashlib.sha256(data).hexdigest() == demosure_hash
        return {"upload_id": upload_id, "plans": plans.plans, "pages": len(pages), "seeded": seeded}

    @app.post("/api/runs")
    async def start_run(body: StartRun) -> dict:
        live_or_503()
        upload_ = uploads.get(body.upload_id)
        if upload_ is None:
            raise HTTPException(404, {"error": "UploadNotFound", "message": "Please upload the policy again."})
        if upload_["plans"] and body.plan and body.plan not in upload_["plans"]:
            raise HTTPException(400, {"error": "UnknownPlan", "message": f"Choose one of: {', '.join(upload_['plans'])}"})
        plan = body.plan or (upload_["plans"][0] if body.plan_assumed and upload_["plans"] else "")
        labels = RunLabels(
            mode="live",
            source="seeded" if hashlib.sha256(upload_["pdf"]).hexdigest() == demosure_hash else "real",
            injected=bool(settings.force_fault),
        )
        client = client_factory(settings)
        client.trace.entries.extend(upload_.get("trace", []))
        run = store.create()
        events = run_pipeline(client, upload_["pdf"], plan, body.trip, plans=upload_["plans"],
                              table_pages=upload_["table_pages"], plan_assumed=body.plan_assumed, labels=labels,
                              cache_dir=cache_dir)

        async def consume() -> None:
            await store.consume(run, events, client.trace.to_json)

        task = asyncio.create_task(consume())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return {"run_id": run.id, "labels": labels.model_dump()}

    def sse(events: AsyncIterator[tuple[int, dict | None]]) -> StreamingResponse:
        async def body():
            async for index, event in events:
                if event is None:
                    yield ": keepalive\n\n"
                else:
                    yield f"id: {index}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        return StreamingResponse(body(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    def resume_from(request: Request) -> int:
        """The browser's EventSource sends Last-Event-ID when it reconnects; resume after it."""
        last = request.headers.get("last-event-id") or request.query_params.get("from")
        return int(last) + 1 if last and last.lstrip("-").isdigit() else 0

    @app.get("/api/runs/{run_id}/events")
    async def run_events(run_id: str, request: Request) -> StreamingResponse:
        run = store.runs.get(run_id)
        if run is None:
            raise HTTPException(404, {"error": "RunNotFound", "message": "This run is no longer available."})
        return sse(stream(run, resume_from(request)))

    @app.get("/api/runs/{run_id}/result")
    def run_result(run_id: str) -> RunResult:
        """A finished run's recorded result, so it can be watched again without re-running it.

        Loading it through the schema fills in fields added after the run was recorded.
        """
        file = store.runs_dir / run_id / "result.json" if store.runs_dir and RUN_ID.fullmatch(run_id) else None
        if file is None or not file.is_file():
            raise HTTPException(404, {"error": "RunNotFound", "message": "This run is no longer available."})
        return RunResult.model_validate_json(file.read_text(encoding="utf-8"))

    @app.get("/api/sample/events")
    async def sample_events(request: Request, speed: float = 1.0) -> StreamingResponse:
        if not (sample_dir / "events.jsonl").exists():
            raise HTTPException(404, {"error": "NoSample", "message": "No recorded sample is available yet."})
        return sse(replay(load_recording(sample_dir), speed=speed, start=resume_from(request)))

    @app.get("/api/sample/policy.pdf")
    def sample_policy() -> FileResponse:
        """The fictional DemoSure policy, so clause links work for any run of it (D32)."""
        if not DEMOSURE_PDF.exists():
            raise HTTPException(404, {"error": "NoSamplePolicy", "message": "The sample policy is not available."})
        return FileResponse(DEMOSURE_PDF, media_type="application/pdf")

    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}")
        def spa(path: str) -> FileResponse:
            # Resolve first, so "../" in the URL can never reach files outside the build folder.
            root = FRONTEND_DIST.resolve()
            file = (root / path).resolve()
            inside = file.is_relative_to(root)
            return FileResponse(file if path and inside and file.is_file() else root / "index.html")

    return app


app = create_app()
