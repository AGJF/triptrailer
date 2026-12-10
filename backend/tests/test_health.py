from fastapi.testclient import TestClient

from app.main import create_app
from tests.test_llm import make_settings


def test_health_reports_live_mode_and_sample(tmp_path):
    client = TestClient(create_app(settings=make_settings(), sample_dir=tmp_path, cache_dir=tmp_path))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "live": False, "sample": False}
