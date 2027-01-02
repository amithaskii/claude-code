"""SQLite metadata store with versioned migrations.

Schema version is tracked with ``PRAGMA user_version``. Each migration runs in
its own transaction, so a failed migration leaves the database unchanged.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE courses (
        id                INTEGER PRIMARY KEY,
        moodle_course_id  TEXT NOT NULL UNIQUE,
        name              TEXT NOT NULL,
        short_name        TEXT,
        moodle_url        TEXT NOT NULL,
        term              TEXT,
        discovered_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        last_synced_at    TEXT
    );

    CREATE TABLE documents (
        id                  INTEGER PRIMARY KEY,
        course_id           INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        moodle_resource_id  TEXT,
        title               TEXT NOT NULL,
        section             TEXT,
        source_url          TEXT NOT NULL UNIQUE,
        file_type           TEXT NOT NULL CHECK (file_type IN
                              ('pdf', 'docx', 'pptx', 'txt', 'html', 'unsupported')),
        mime_type           TEXT,
        local_path          TEXT,
        content_hash        TEXT,
        size_bytes          INTEGER,
        status              TEXT NOT NULL DEFAULT 'discovered' CHECK (status IN
                              ('discovered', 'downloaded', 'indexed', 'duplicate', 'failed')),
        duplicate_of        INTEGER REFERENCES documents(id) ON DELETE SET NULL,
        error_message       TEXT,
        created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        updated_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
    );
    CREATE INDEX idx_documents_course ON documents(course_id);
    CREATE INDEX idx_documents_hash ON documents(content_hash);

    CREATE TABLE sync_runs (
        id                INTEGER PRIMARY KEY,
        started_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        finished_at       TEXT,
        status            TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
        courses_seen      INTEGER NOT NULL DEFAULT 0,
        documents_new     INTEGER NOT NULL DEFAULT 0,
        documents_updated INTEGER NOT NULL DEFAULT 0,
        error_message     TEXT
    );
    """,
}

SCHEMA_VERSION = max(MIGRATIONS)


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a connection with foreign keys enforced and WAL journaling."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def current_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn: sqlite3.Connection) -> int:
    """Apply any pending migrations and return the resulting schema version."""
    version = current_version(conn)
    if version > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema v{version} is newer than this app (v{SCHEMA_VERSION})."
        )
    conn.commit()  # never start a migration inside an implicit transaction
    for target in sorted(MIGRATIONS):
        if target <= version:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in _split_statements(MIGRATIONS[target]):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {int(target)}")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        version = target
    return version


def _split_statements(script: str) -> list[str]:
    # Migrations are fixed, trusted strings in this module, with no semicolons
    # inside literals, so splitting on ';' is safe here.
    return [part.strip() for part in script.split(";") if part.strip()]
