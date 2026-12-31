from __future__ import annotations

from fastapi.testclient import TestClient

from app import repository as repo
from app.config import Settings
from app.db import SCHEMA_VERSION, connect


def test_health_reports_schema_and_data_dir(client: TestClient, settings: Settings) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["schema_version"] == SCHEMA_VERSION
    assert body["data_dir"] == str(settings.data_dir)


def test_courses_and_documents_endpoints(client: TestClient, settings: Settings) -> None:
    conn = connect(settings.db_path)
    course = repo.upsert_course(conn, moodle_course_id="7", name="Economics 101", moodle_url="https://m/c/7")
    repo.upsert_document(conn, course_id=course, source_url="https://m/r/9", title="Syllabus", file_type="pdf")
    conn.commit()
    conn.close()

    courses = client.get("/api/courses").json()
    assert courses[0]["name"] == "Economics 101"
    assert courses[0]["document_count"] == 1

    docs = client.get("/api/documents", params={"course_id": course}).json()
    assert [d["title"] for d in docs] == ["Syllabus"]
    assert client.get("/api/documents", params={"course_id": 999}).json() == []


def test_sync_runs_endpoint_empty_by_default(client: TestClient) -> None:
    assert client.get("/api/sync/runs").json() == []


def test_cors_allows_local_frontend_only(client: TestClient) -> None:
    ok = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    denied = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in denied.headers


def test_settings_from_env_defaults(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("TELHAI_DATA_DIR", str(tmp_path / "hub"))
    monkeypatch.delenv("TELHAI_MOODLE_URL", raising=False)
    s = Settings.from_env()
    assert s.data_dir == (tmp_path / "hub").resolve()
    assert s.db_path == s.data_dir / "study_hub.sqlite3"
    assert s.moodle_url == "https://moodle.telhai.ac.il"
