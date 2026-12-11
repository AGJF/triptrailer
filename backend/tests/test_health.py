import hashlib

from fastapi.testclient import TestClient

from app.main import DEMOSURE_PDF, create_app
from tests.test_llm import make_settings


def test_health_reports_live_mode_and_sample(tmp_path):
    client = TestClient(create_app(settings=make_settings(), sample_dir=tmp_path, cache_dir=tmp_path))
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert {k: body[k] for k in ("status", "live", "sample")} == {"status": "ok", "live": False, "sample": False}


def test_health_gives_the_demosure_hash_and_serves_its_pdf(tmp_path):
    client = TestClient(create_app(settings=make_settings(), sample_dir=tmp_path, cache_dir=tmp_path))
    expected = hashlib.sha256(DEMOSURE_PDF.read_bytes()).hexdigest()
    assert client.get("/api/health").json()["sample_pdf_sha256"] == expected
    pdf = client.get("/api/sample-policy.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert hashlib.sha256(pdf.content).hexdigest() == expected
