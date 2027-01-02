"""Data-access functions for courses, documents and sync runs.

Every function takes an open connection and does not commit on its own; the
caller owns the transaction boundary (see ``connection_scope``).
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from collections.abc import Iterator
from typing import Any

ALLOWED_FILE_TYPES = frozenset({"pdf", "docx", "pptx", "txt", "html"})


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


# --- courses ---------------------------------------------------------------

def upsert_course(
    conn: sqlite3.Connection,
    *,
    moodle_course_id: str,
    name: str,
    moodle_url: str,
    short_name: str | None = None,
    term: str | None = None,
) -> int:
    row = conn.execute(
        """
        INSERT INTO courses (moodle_course_id, name, short_name, moodle_url, term)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(moodle_course_id) DO UPDATE SET
            name = excluded.name,
            short_name = excluded.short_name,
            moodle_url = excluded.moodle_url,
            term = excluded.term
        RETURNING id
        """,
        (moodle_course_id, name, short_name, moodle_url, term),
    ).fetchone()
    return int(row["id"])


def list_courses(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT c.*, COUNT(d.id) AS document_count
        FROM courses c
        LEFT JOIN documents d ON d.course_id = c.id AND d.status != 'duplicate'
        GROUP BY c.id
        ORDER BY c.name COLLATE NOCASE
        """
    ).fetchall()
    return [dict(r) for r in rows]


# --- documents -------------------------------------------------------------

def upsert_document(
    conn: sqlite3.Connection,
    *,
    course_id: int,
    source_url: str,
    title: str,
    file_type: str,
    moodle_resource_id: str | None = None,
    section: str | None = None,
    mime_type: str | None = None,
) -> tuple[int, bool]:
    """Insert or refresh a document keyed by its Moodle source URL.

    Returns ``(document_id, created)``. ``file_type`` values outside the
    supported set are stored as ``unsupported`` rather than rejected, so the
    library still shows that the resource exists.
    """
    stored_type = file_type if file_type in ALLOWED_FILE_TYPES else "unsupported"
    existing = conn.execute(
        "SELECT id FROM documents WHERE source_url = ?", (source_url,)
    ).fetchone()
    if existing is None:
        row = conn.execute(
            """
            INSERT INTO documents
                (course_id, source_url, title, file_type, moodle_resource_id, section, mime_type)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (course_id, source_url, title, stored_type, moodle_resource_id, section, mime_type),
        ).fetchone()
        return int(row["id"]), True

    conn.execute(
        """
        UPDATE documents
        SET course_id = ?, title = ?, section = ?, mime_type = COALESCE(?, mime_type),
            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        WHERE id = ?
        """,
        (course_id, title, section, mime_type, existing["id"]),
    )
    return int(existing["id"]), False


def record_download(
    conn: sqlite3.Connection,
    *,
    document_id: int,
    local_path: str,
    content_hash: str,
    size_bytes: int,
    mime_type: str | None = None,
) -> str:
    """Store download details and mark exact-content duplicates.

    If another non-duplicate document already has the same SHA-256, this
    document is marked ``duplicate`` and points at the original, so it is never
    indexed twice. Returns the resulting status.
    """
    original = conn.execute(
        """
        SELECT id FROM documents
        WHERE content_hash = ? AND id != ? AND status != 'duplicate'
        ORDER BY id LIMIT 1
        """,
        (content_hash, document_id),
    ).fetchone()
    status = "duplicate" if original else "downloaded"
    conn.execute(
        """
        UPDATE documents
        SET local_path = ?, content_hash = ?, size_bytes = ?,
            mime_type = COALESCE(?, mime_type), status = ?,
            duplicate_of = ?, error_message = NULL,
            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        WHERE id = ?
        """,
        (
            local_path,
            content_hash,
            size_bytes,
            mime_type,
            status,
            original["id"] if original else None,
            document_id,
        ),
    )
    return status


def list_documents(
    conn: sqlite3.Connection, *, course_id: int | None = None
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM documents"
    params: tuple[Any, ...] = ()
    if course_id is not None:
        sql += " WHERE course_id = ?"
        params = (course_id,)
    sql += " ORDER BY title COLLATE NOCASE"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_document(conn: sqlite3.Connection, document_id: int) -> dict[str, Any] | None:
    return _row(conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone())


# --- sync runs -------------------------------------------------------------

def start_sync_run(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "INSERT INTO sync_runs (status) VALUES ('running') RETURNING id"
    ).fetchone()
    return int(row["id"])


def finish_sync_run(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    status: str,
    courses_seen: int = 0,
    documents_new: int = 0,
    documents_updated: int = 0,
    error_message: str | None = None,
) -> None:
    if status not in ("succeeded", "failed"):
        raise ValueError(f"invalid final sync status: {status}")
    conn.execute(
        """
        UPDATE sync_runs
        SET finished_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), status = ?,
            courses_seen = ?, documents_new = ?, documents_updated = ?, error_message = ?
        WHERE id = ?
        """,
        (status, courses_seen, documents_new, documents_updated, error_message, run_id),
    )


def list_sync_runs(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]
