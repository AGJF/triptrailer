import dataclasses
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.llm import OVERLOADED_MESSAGE, FakeLLM, LLMClient, TransientError
from app.main import create_app
from app.runs import RunStore
from tests.test_llm import make_settings
from tests.test_pipeline import Responder

DEMOSURE = Path(__file__).resolve().parents[2] / "data" / "demo_policy" / "demosure.pdf"
TRIP = "Me (34) and my mum (66), a week skiing in Niseko"


class ApiResponder(Responder):
    def __call__(self, system: str, user: str):
        if system.splitlines()[0] == "# Plan detector":
            return {"is_travel_policy": True, "plans": [], "table_pages": []}
        return super().__call__(system, user)


async def _no_sleep(seconds):
    return None


def make_api(tmp_path, api_key="test-key"):
    settings = dataclasses.replace(make_settings(), api_key=api_key)
    factory = lambda s: LLMClient(s, FakeLLM(responder=ApiResponder()), sleep=_no_sleep)  # noqa: E731
    app = create_app(settings=settings, client_factory=factory, store=RunStore(tmp_path / "runs"),
                     sample_dir=tmp_path / "sample", cache_dir=tmp_path / "cache")
    return TestClient(app)


def read_sse(client: TestClient, url: str, headers: dict | None = None) -> list[dict]:
    events = []
    with client.stream("GET", url, headers=headers or {}) as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def upload_demosure(client: TestClient):
    return client.post("/api/uploads", files={"pdf": ("demosure.pdf", DEMOSURE.read_bytes(), "application/pdf")})


def test_upload_rejects_a_file_that_is_not_a_pdf(tmp_path):
    with make_api(tmp_path) as client:
        response = client.post("/api/uploads", files={"pdf": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 400
    assert "isn't a PDF" in response.json()["detail"]["message"]


def test_without_api_key_live_mode_points_to_the_sample(tmp_path):
    with make_api(tmp_path, api_key="") as client:
        response = upload_demosure(client)
    assert response.status_code == 503
    assert "Watch the recorded sample" in response.json()["detail"]["message"]


def test_upload_run_and_stream_to_the_end(tmp_path):
    with make_api(tmp_path) as client:
        uploaded = upload_demosure(client).json()
        assert uploaded["seeded"] is True
        started = client.post("/api/runs", json={"upload_id": uploaded["upload_id"], "trip": TRIP}).json()
        assert started["labels"] == {"mode": "live", "source": "seeded", "injected": False}
        events = read_sse(client, f"/api/runs/{started['run_id']}/events")
    assert events[0]["type"] == "stage_started"
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["labels"]["source"] == "seeded"
    assert [e["t"] for e in events] == sorted(e["t"] for e in events)

    folder = tmp_path / "runs" / started["run_id"]
    recorded = [json.loads(line) for line in (folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(recorded) == len(events)
    assert json.loads((folder / "result.json").read_text(encoding="utf-8"))["scenes"]
    assert json.loads((folder / "trace.json").read_text(encoding="utf-8"))


def test_reconnect_resumes_after_the_last_event_seen(tmp_path):
    with make_api(tmp_path) as client:
        uploaded = upload_demosure(client).json()
        run_id = client.post("/api/runs", json={"upload_id": uploaded["upload_id"], "trip": TRIP}).json()["run_id"]
        everything = read_sse(client, f"/api/runs/{run_id}/events")
        resumed = read_sse(client, f"/api/runs/{run_id}/events", headers={"Last-Event-ID": "4"})
    assert resumed == everything[5:]


def test_unknown_upload_asks_to_upload_again(tmp_path):
    with make_api(tmp_path) as client:
        response = client.post("/api/runs", json={"upload_id": "nope", "trip": TRIP})
    assert response.status_code == 404


def test_sample_replays_a_recorded_run_as_replay(tmp_path):
    with make_api(tmp_path) as client:
        uploaded = upload_demosure(client).json()
        run_id = client.post("/api/runs", json={"upload_id": uploaded["upload_id"], "trip": TRIP}).json()["run_id"]
        live = read_sse(client, f"/api/runs/{run_id}/events")
        (tmp_path / "runs" / run_id).rename(tmp_path / "sample")
        replayed = read_sse(client, "/api/sample/events?speed=1000")
    assert [e["type"] for e in replayed] == [e["type"] for e in live]
    assert all(e["mode"] == "replay" for e in replayed)
    assert replayed[-1]["result"]["labels"]["mode"] == "replay"


def test_sample_missing_is_a_clear_404(tmp_path):
    with make_api(tmp_path) as client:
        response = client.get("/api/sample/events")
    assert response.status_code == 404
    assert "No recorded sample" in response.json()["detail"]["message"]


def test_run_trace_includes_the_plan_detector_call_from_the_upload(tmp_path):
    with make_api(tmp_path) as client:
        uploaded = upload_demosure(client).json()
        started = client.post("/api/runs", json={"upload_id": uploaded["upload_id"], "trip": TRIP}).json()
        events = read_sse(client, f"/api/runs/{started['run_id']}/events")
    assert "plan_detector" in events[-1]["result"]["trace_by_role"]


def test_sample_policy_pdf_is_served_for_clause_links(tmp_path):
    with make_api(tmp_path) as client:
        response = client.get("/api/sample/policy.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_a_finished_run_can_be_reopened_by_id(tmp_path):
    with make_api(tmp_path) as client:
        uploaded = upload_demosure(client).json()
        started = client.post("/api/runs", json={"upload_id": uploaded["upload_id"], "trip": TRIP}).json()
        read_sse(client, f"/api/runs/{started['run_id']}/events")
        response = client.get(f"/api/runs/{started['run_id']}/result")
    assert response.status_code == 200
    assert response.json()["scenes"]


def test_a_run_recorded_before_newer_fields_still_reopens(tmp_path):
    with make_api(tmp_path) as client:
        uploaded = upload_demosure(client).json()
        started = client.post("/api/runs", json={"upload_id": uploaded["upload_id"], "trip": TRIP}).json()
        read_sse(client, f"/api/runs/{started['run_id']}/events")
        file = tmp_path / "runs" / started["run_id"] / "result.json"
        old = json.loads(file.read_text(encoding="utf-8"))
        for scene in old["scenes"]:
            del scene["citation_fixes"], scene["unverified_reason"]
        file.write_text(json.dumps(old), encoding="utf-8")
        response = client.get(f"/api/runs/{started['run_id']}/result")
    assert response.status_code == 200
    assert all(scene["citation_fixes"] == [] for scene in response.json()["scenes"])


def test_reopening_rejects_unknown_ids_and_paths(tmp_path):
    with make_api(tmp_path) as client:
        assert client.get("/api/runs/0123456789ab/result").status_code == 404
        response = client.get("/api/runs/..%2F..%2Fsecret/result")
    assert response.status_code != 200 or "text/html" in response.headers["content-type"]


def test_frontend_fallback_never_serves_files_outside_the_build(tmp_path, monkeypatch):
    import app.main as main

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (tmp_path / ".env").write_text("GEMINI_API_KEY=secret", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)
    with make_api(tmp_path) as client:
        for url in ["/..%2F.env", "/%2E%2E/.env", "/assets/..%2F..%2F.env"]:
            response = client.get(url)
            assert "secret" not in response.text, url
        assert "app" in client.get("/anything").text


def test_upload_when_the_ai_stays_busy_gives_the_final_overloaded_message(tmp_path):
    settings = dataclasses.replace(make_settings(), api_key="test-key")
    factory = lambda s: LLMClient(s, FakeLLM(responder=lambda *_: TransientError("503")), sleep=_no_sleep)  # noqa: E731
    app = create_app(settings=settings, client_factory=factory, store=RunStore(tmp_path / "runs"),
                     sample_dir=tmp_path / "sample", cache_dir=tmp_path / "cache")
    with TestClient(app) as client:
        response = upload_demosure(client)
    assert response.status_code == 502
    assert response.json()["detail"]["message"] == OVERLOADED_MESSAGE
    assert "Retrying" not in response.json()["detail"]["message"]


def test_health_reports_the_recorded_samples_own_labels(tmp_path):
    sample = tmp_path / "sample"
    sample.mkdir()
    (sample / "events.jsonl").write_text("{}\n", encoding="utf-8")
    result = json.loads((Path(__file__).resolve().parents[2] / "runs" / "sample" / "result.json").read_text(encoding="utf-8"))
    result["labels"] = {"mode": "live", "source": "seeded", "injected": True}
    (sample / "result.json").write_text(json.dumps(result), encoding="utf-8")
    with make_api(tmp_path) as client:
        labels = client.get("/api/health").json()["sample_labels"]
    assert labels == {"mode": "replay", "source": "seeded", "injected": True}
