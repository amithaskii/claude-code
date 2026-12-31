"""FastAPI application factory for the Tel-Hai Study Hub backend."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__, repository
from app.config import Settings
from app.db import connect, current_version, migrate


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        conn = connect(settings.db_path)
        try:
            migrate(conn)
        finally:
            conn.close()
        yield

    app = FastAPI(title="Tel-Hai Study Hub API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
        conn = connect(request.app.state.settings.db_path)
        try:
            yield conn
        finally:
            conn.close()

    @app.get("/api/health")
    def health(request: Request) -> dict[str, object]:
        conn = connect(request.app.state.settings.db_path)
        try:
            schema_version = current_version(conn)
        finally:
            conn.close()
        return {
            "status": "ok",
            "version": __version__,
            "schema_version": schema_version,
            "data_dir": str(request.app.state.settings.data_dir),
        }

    @app.get("/api/courses")
    def courses(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
        return repository.list_courses(conn)

    @app.get("/api/documents")
    def documents(
        course_id: int | None = None, conn: sqlite3.Connection = Depends(get_conn)
    ) -> list[dict[str, object]]:
        return repository.list_documents(conn, course_id=course_id)

    @app.get("/api/sync/runs")
    def sync_runs(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
        return repository.list_sync_runs(conn)

    return app
