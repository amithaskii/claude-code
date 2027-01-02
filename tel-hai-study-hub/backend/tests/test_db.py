from __future__ import annotations

import sqlite3

import pytest

from app import repository as repo
from app.config import Settings
from app.db import MIGRATIONS, SCHEMA_VERSION, connect, current_version, migrate


def test_migrate_creates_schema_and_sets_version(settings: Settings) -> None:
    conn = connect(settings.db_path)
    assert migrate(conn) == SCHEMA_VERSION
    assert current_version(conn) == SCHEMA_VERSION
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"courses", "documents", "sync_runs"} <= tables
    conn.close()


def test_migrate_is_idempotent(conn: sqlite3.Connection) -> None:
    assert migrate(conn) == SCHEMA_VERSION
    assert migrate(conn) == SCHEMA_VERSION


def test_foreign_keys_are_enforced(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO documents (course_id, source_url, title, file_type) VALUES (999, 'u', 't', 'pdf')"
        )


def test_failed_migration_rolls_back(settings: Settings, monkeypatch) -> None:
    broken = {1: "CREATE TABLE ok (id INTEGER); CREATE TABLE ok (id INTEGER)"}
    monkeypatch.setattr("app.db.MIGRATIONS", broken)
    monkeypatch.setattr("app.db.SCHEMA_VERSION", 1)
    conn = connect(settings.db_path)
    with pytest.raises(sqlite3.OperationalError):
        migrate(conn)
    assert current_version(conn) == 0
    assert conn.execute("SELECT name FROM sqlite_master WHERE name='ok'").fetchone() is None
    conn.close()


def test_newer_schema_is_refused(settings: Settings) -> None:
    conn = connect(settings.db_path)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 5}")
    with pytest.raises(RuntimeError, match="newer"):
        migrate(conn)
    conn.close()


def test_upsert_course_updates_existing_row(conn: sqlite3.Connection) -> None:
    first = repo.upsert_course(conn, moodle_course_id="101", name="Intro", moodle_url="https://m/c/101")
    second = repo.upsert_course(conn, moodle_course_id="101", name="Intro (renamed)", moodle_url="https://m/c/101")
    conn.commit()
    assert first == second
    courses = repo.list_courses(conn)
    assert len(courses) == 1
    assert courses[0]["name"] == "Intro (renamed)"


def test_document_upsert_is_keyed_by_source_url(conn: sqlite3.Connection) -> None:
    course = repo.upsert_course(conn, moodle_course_id="1", name="C", moodle_url="u")
    doc_id, created = repo.upsert_document(
        conn, course_id=course, source_url="https://m/r/1", title="Week 1", file_type="pdf"
    )
    same_id, created_again = repo.upsert_document(
        conn, course_id=course, source_url="https://m/r/1", title="Week 1 (v2)", file_type="pdf"
    )
    assert created is True and created_again is False and doc_id == same_id
    assert repo.get_document(conn, doc_id)["title"] == "Week 1 (v2)"


def test_unknown_file_type_is_stored_as_unsupported(conn: sqlite3.Connection) -> None:
    course = repo.upsert_course(conn, moodle_course_id="1", name="C", moodle_url="u")
    doc_id, _ = repo.upsert_document(
        conn, course_id=course, source_url="https://m/r/2", title="Video", file_type="mp4"
    )
    assert repo.get_document(conn, doc_id)["file_type"] == "unsupported"


def test_duplicate_content_is_flagged_not_reindexed(conn: sqlite3.Connection) -> None:
    course = repo.upsert_course(conn, moodle_course_id="1", name="C", moodle_url="u")
    original, _ = repo.upsert_document(conn, course_id=course, source_url="a", title="A", file_type="pdf")
    copy, _ = repo.upsert_document(conn, course_id=course, source_url="b", title="A copy", file_type="pdf")
    assert repo.record_download(conn, document_id=original, local_path="x.pdf", content_hash="h", size_bytes=10) == "downloaded"
    assert repo.record_download(conn, document_id=copy, local_path="y.pdf", content_hash="h", size_bytes=10) == "duplicate"
    dup = repo.get_document(conn, copy)
    assert dup["duplicate_of"] == original
    # Duplicates do not count towards the course's document total.
    assert repo.list_courses(conn)[0]["document_count"] == 1


def test_sync_run_lifecycle(conn: sqlite3.Connection) -> None:
    run_id = repo.start_sync_run(conn)
    repo.finish_sync_run(conn, run_id, status="succeeded", courses_seen=3, documents_new=5)
    conn.commit()
    run = repo.list_sync_runs(conn)[0]
    assert run["status"] == "succeeded" and run["documents_new"] == 5 and run["finished_at"]


def test_sync_run_rejects_invalid_final_status(conn: sqlite3.Connection) -> None:
    run_id = repo.start_sync_run(conn)
    with pytest.raises(ValueError):
        repo.finish_sync_run(conn, run_id, status="running")


def test_migrations_are_ordered_and_contiguous() -> None:
    assert sorted(MIGRATIONS) == list(range(1, SCHEMA_VERSION + 1))
